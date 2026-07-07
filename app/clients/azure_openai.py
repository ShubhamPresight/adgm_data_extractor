import json

import httpx
from openai import AsyncAzureOpenAI

from app.models import AzureOpenAICredentials, Dossier
from app.tls import httpx_verify


class AzureOpenAIEnricher:
    def __init__(self, credentials: AzureOpenAICredentials) -> None:
        self.credentials = credentials
        self.client = AsyncAzureOpenAI(
            azure_endpoint=str(credentials.endpoint).rstrip("/"),
            api_key=credentials.api_key.get_secret_value(),
            api_version=credentials.api_version,
            http_client=httpx.AsyncClient(verify=httpx_verify()),
        )

    async def enrich(self, base_dossier: Dossier, evidence: list[dict[str, str]]) -> tuple[Dossier, str | None]:
        system = (
            "You produce concise business-meeting dossiers from supplied evidence only. "
            "Return valid JSON matching the requested keys. Mark unknown facts as null or empty arrays. "
            "Do not invent AUM, net worth, investments, roles, or KYC findings."
        )
        user = {
            "subject_name": base_dossier.subject_name,
            "subject_type": base_dossier.subject_type,
            "existing_companies_house": [company.model_dump(exclude={"raw"}) for company in base_dossier.companies_house],
            "companies_house_officers": [officer.model_dump(exclude={"raw"}) for officer in base_dossier.companies_house_officers],
            "wikidata": [entity.model_dump(exclude={"raw"}) for entity in base_dossier.wikidata],
            "kruncher": base_dossier.kruncher.model_dump() if base_dossier.kruncher else None,
            "kruncher_projects": base_dossier.kruncher_projects.model_dump() if base_dossier.kruncher_projects else None,
            "evidence": evidence,
            "schema_keys": [
                "headline",
                "profile_background",
                "company_profile",
                "known_roles",
                "aum",
                "investments",
                "key_entities",
                "geography",
                "kyc_checks",
                "meeting_angles",
                "openers",
                "risks_or_gaps",
            ],
        }

        try:
            completion = await self.client.chat.completions.create(
                model=self.credentials.deployment,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps(user)},
                ],
                response_format={"type": "json_object"},
            )
            content = completion.choices[0].message.content or "{}"
            enriched = json.loads(content)
        except Exception as exc:
            return base_dossier, f"Azure OpenAI enrichment failed: {exc}"

        update = base_dossier.model_dump()
        for key, value in enriched.items():
            if key in update and value not in (None, "", []):
                update[key] = self._normalize_value(key, value)
        return Dossier.model_validate(update), None

    def _normalize_value(self, key: str, value):
        list_fields = {
            "known_roles",
            "investments",
            "key_entities",
            "geography",
            "kyc_checks",
            "meeting_angles",
            "openers",
            "risks_or_gaps",
        }
        string_fields = {"headline", "profile_background", "company_profile", "aum"}

        if key in list_fields:
            if isinstance(value, list):
                return [self._format_list_item(item) for item in value if item not in (None, "")]
            if isinstance(value, dict):
                items = []
                for item_key, item_value in value.items():
                    if item_value in (None, "", []):
                        continue
                    items.append(f"{item_key}: {item_value}")
                return items
            return [str(value)]

        if key in string_fields and not isinstance(value, str):
            return json.dumps(value, ensure_ascii=False)

        return value

    def _format_list_item(self, item) -> str:
        if isinstance(item, dict):
            preferred_keys = ["name", "company_name", "role", "title", "status", "company_number", "description"]
            parts = [str(item[key]) for key in preferred_keys if item.get(key)]
            if parts:
                return " | ".join(parts)
            return json.dumps(item, ensure_ascii=False)
        return str(item)
