import json

from app.clients.azure_openai import AzureOpenAIEnricher
from app.clients.companies_house import CompaniesHouseClient
from app.clients.kruncher import KruncherClient
from app.clients.web_search import WebDiscoveryClient
from app.clients.wikidata import WikidataClient
from app.config import Settings
from app.models import AzureOpenAICredentials, ConfidenceScore, Dossier, DossierRequest, Source


class DossierService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.companies_house = CompaniesHouseClient(settings.companies_house_api_key)
        self.kruncher = KruncherClient(settings.kruncher_api_key, settings.kruncher_base_url, settings.web_fetch_timeout_seconds)
        self.web = WebDiscoveryClient(settings.web_search_max_results, settings.web_fetch_timeout_seconds)
        self.wikidata = WikidataClient(settings.web_fetch_timeout_seconds)

    async def build(self, request: DossierRequest) -> tuple[Dossier, list[str]]:
        warnings: list[str] = []
        companies = []
        officers = []
        wikidata_entities = []
        kruncher_research = None
        kruncher_projects = None
        if request.subject_type == "organization":
            kruncher_projects, kruncher_projects_warning = await self.kruncher.search_projects(request.name)
            if kruncher_projects_warning:
                warnings.append(kruncher_projects_warning)

            companies, company_warning = await self.companies_house.search_companies(request.name)
            if company_warning:
                warnings.append(company_warning)
        else:
            if request.company_name:
                kruncher_research, kruncher_warning = await self.kruncher.research_person(
                    request.name,
                    request.company_name,
                    request.person_type,
                )
                if kruncher_warning:
                    warnings.append(kruncher_warning)

            officers, officer_warning = await self.companies_house.search_officers(request.name)
            if officer_warning:
                warnings.append(officer_warning)

            wikidata_entities, wikidata_warning = await self.wikidata.search_person(request.name)
            if wikidata_warning:
                warnings.append(wikidata_warning)

        sources: list[Source] = []
        evidence: list[dict[str, str]] = []
        if request.subject_type == "person" and not kruncher_research and request.include_web_search and self.settings.enable_web_search:
            try:
                sources = await self.web.search(request.name, request.subject_type)
                evidence = await self.web.fetch_source_texts(sources)
            except Exception as exc:
                warnings.append(f"Web discovery failed: {exc}")

        evidence.extend(self._structured_evidence(officers, wikidata_entities, kruncher_research, kruncher_projects))

        dossier = Dossier(
            subject_name=request.name,
            subject_type=request.subject_type,
            headline=self._initial_headline(request, companies),
            profile_background=self._initial_background(request, evidence),
            company_profile=self._initial_company_profile(companies),
            companies_house=companies,
            companies_house_officers=officers,
            wikidata=wikidata_entities,
            kruncher=kruncher_research,
            kruncher_projects=kruncher_projects,
            sources=sources,
            kyc_checks=[
                "Sanctions/watchlists: pending analyst review",
                "PEP screening: pending analyst review",
                "Adverse media: pending analyst review",
                "UBO/source of wealth: pending analyst review",
            ],
            risks_or_gaps=["AUM and investment values require source confirmation unless shown in evidence."],
        )

        credentials = request.azure_openai or self._credentials_from_settings()
        if credentials:
            dossier, enrich_warning = await AzureOpenAIEnricher(credentials).enrich(dossier, evidence)
            if enrich_warning:
                warnings.append(enrich_warning)
        else:
            warnings.append("Azure OpenAI credentials not configured; returned source-backed raw dossier fields only.")

        return dossier, warnings

    def to_profile_response(self, dossier: Dossier) -> tuple[dict, dict[str, ConfidenceScore], float, dict]:
        profile = {
            "name": dossier.subject_name,
            "type": dossier.subject_type,
            "headline": dossier.headline,
            "profile_background": dossier.profile_background,
            "company_profile": dossier.company_profile,
            "known_roles": dossier.known_roles,
            "aum": dossier.aum,
            "investments": dossier.investments,
            "key_entities": dossier.key_entities,
            "geography": dossier.geography,
            "kyc_checks": dossier.kyc_checks,
            "meeting_angles": dossier.meeting_angles,
            "openers": dossier.openers,
            "risks_or_gaps": dossier.risks_or_gaps,
            "companies_house": [company.model_dump(exclude={"raw"}) for company in dossier.companies_house],
            "companies_house_officers": [officer.model_dump(exclude={"raw"}) for officer in dossier.companies_house_officers],
            "wikidata": [entity.model_dump(exclude={"raw"}) for entity in dossier.wikidata],
            "kruncher": dossier.kruncher.model_dump() if dossier.kruncher else None,
            "kruncher_projects": dossier.kruncher_projects.model_dump() if dossier.kruncher_projects else None,
        }
        confidence = self._confidence(profile, dossier)
        scored_fields = [field.score for field in confidence.values()]
        overall = round(sum(scored_fields) / len(scored_fields), 2) if scored_fields else 0.0
        entity = self._most_probable_entity(dossier, profile, confidence, overall)
        return profile, confidence, overall, entity

    def _most_probable_entity(self, dossier: Dossier, profile: dict, confidence: dict[str, ConfidenceScore], overall_confidence: float) -> dict:
        if dossier.subject_type == "organization":
            primary_company = dossier.companies_house[0] if dossier.companies_house else None
            return self._drop_empty({
                "name": primary_company.company_name if primary_company else dossier.subject_name,
                "input_name": dossier.subject_name,
                "type": "organization",
                "summary": dossier.headline,
                "company_number": primary_company.company_number if primary_company else None,
                "company_status": primary_company.company_status if primary_company else None,
                "company_type": primary_company.company_type if primary_company else None,
                "date_of_creation": primary_company.date_of_creation if primary_company else None,
                "registered_address": primary_company.address_snippet if primary_company else None,
                "aum": dossier.aum,
                "investments": self._compact_items(dossier.investments),
                "affiliated_entities": self._compact_items(dossier.key_entities),
                "geography": self._compact_items(dossier.geography),
                "kruncher_projects": self._compact_kruncher_projects(dossier.kruncher_projects),
                "overall_confidence": overall_confidence,
            })

        primary_officer = dossier.companies_house_officers[0] if dossier.companies_house_officers else None
        wikidata_match = dossier.wikidata[0] if dossier.wikidata else None
        probable_name = primary_officer.title if primary_officer else wikidata_match.label if wikidata_match else dossier.subject_name
        return self._drop_empty({
            "name": probable_name,
            "input_name": dossier.subject_name,
            "type": "person",
            "summary": dossier.headline,
            "date_of_birth": primary_officer.date_of_birth if primary_officer else None,
            "known_roles": self._compact_items(dossier.known_roles),
            "aum": dossier.aum,
            "assets": self._extract_asset_like_items(dossier),
            "investments": self._compact_items(dossier.investments),
            "affiliated_companies": self._compact_items(dossier.key_entities),
            "geography": self._compact_items(dossier.geography),
            "companies_house_officer_matches": [officer.model_dump(exclude={"raw"}) for officer in dossier.companies_house_officers],
            "wikidata_match": wikidata_match.model_dump(exclude={"raw"}) if wikidata_match else None,
            "kruncher": self._compact_kruncher(dossier.kruncher),
            "overall_confidence": overall_confidence,
        })

    def _extract_asset_like_items(self, dossier: Dossier) -> list[str]:
        asset_terms = ("asset", "property", "real estate", "holding", "wealth", "net worth")
        items = dossier.investments + dossier.key_entities
        return self._compact_items([item for item in items if any(term in item.lower() for term in asset_terms)])

    def _compact_items(self, items: list[str]) -> list:
        return [self._strip_audit_keys(self._parse_jsonish(item)) for item in items]

    def _parse_jsonish(self, value: str):
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        if not ((stripped.startswith("{") and stripped.endswith("}")) or (stripped.startswith("[") and stripped.endswith("]"))):
            return value
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return value

    def _strip_audit_keys(self, value):
        audit_keys = {"source", "source_url", "evidence", "basis", "reason", "details", "notes"}
        if isinstance(value, dict):
            return self._drop_empty({key: self._strip_audit_keys(item) for key, item in value.items() if key not in audit_keys})
        if isinstance(value, list):
            return [self._strip_audit_keys(item) for item in value if item not in (None, "", [], {})]
        return value

    def _drop_empty(self, value: dict) -> dict:
        return {key: item for key, item in value.items() if item not in (None, "", [], {})}

    def _compact_kruncher(self, kruncher_research) -> dict | None:
        if not kruncher_research:
            return None
        return self._strip_audit_keys(kruncher_research.raw)

    def _compact_kruncher_projects(self, kruncher_projects) -> dict | None:
        if not kruncher_projects:
            return None
        return self._strip_audit_keys(kruncher_projects.raw)

    def _confidence(self, profile: dict, dossier: Dossier) -> dict[str, ConfidenceScore]:
        has_companies_house = bool(dossier.companies_house)
        has_officers = bool(dossier.companies_house_officers)
        has_wikidata = bool(dossier.wikidata)
        has_kruncher = bool(dossier.kruncher)
        has_kruncher_projects = bool(dossier.kruncher_projects)
        has_sources = bool(dossier.sources)
        confidence: dict[str, ConfidenceScore] = {}
        for key, value in profile.items():
            present = value not in (None, "", [])
            if key == "companies_house":
                score = 0.92 if has_companies_house else 0.0
                if has_companies_house:
                    reason = "Direct Companies House API match."
                elif dossier.subject_type == "person":
                    reason = "Not searched for person subjects."
                else:
                    reason = "No Companies House match available."
            elif key == "companies_house_officers":
                score = 0.78 if has_officers else 0.0
                reason = "Direct Companies House officer search match." if has_officers else "No Companies House officer match available."
            elif key == "wikidata":
                score = 0.7 if has_wikidata else 0.0
                reason = "Wikidata entity match." if has_wikidata else "No Wikidata entity match available."
            elif key == "kruncher":
                score = 0.86 if has_kruncher else 0.0
                reason = "Kruncher person research result." if has_kruncher else "No Kruncher research result available."
            elif key == "kruncher_projects":
                score = 0.86 if has_kruncher_projects else 0.0
                reason = "Kruncher project search result." if has_kruncher_projects else "No Kruncher project search result available."
            elif key in {"name", "type"}:
                score = 1.0
                reason = "Provided by request."
            elif present and has_sources:
                score = 0.72
                reason = "Derived from public web evidence and optional LLM synthesis; analyst review recommended."
            elif present and (has_kruncher or has_officers or has_wikidata):
                score = 0.7 if has_kruncher else 0.62
                reason = "Derived from person-specific enrichment evidence and optional LLM synthesis; analyst review recommended."
            elif present and (has_companies_house or has_kruncher_projects):
                score = 0.72 if has_kruncher_projects else 0.65
                reason = "Derived from organization enrichment evidence and optional LLM synthesis; analyst review recommended."
            elif present:
                score = 0.45
                reason = "Generated from limited request context; needs source confirmation."
            else:
                score = 0.0
                reason = "Not found in available evidence."
            confidence[key] = ConfidenceScore(score=score, reason=reason)
        return confidence

    def _credentials_from_settings(self) -> AzureOpenAICredentials | None:
        if not all([
            self.settings.azure_openai_endpoint,
            self.settings.azure_openai_api_key,
            self.settings.azure_openai_deployment,
        ]):
            return None
        return AzureOpenAICredentials(
            endpoint=self.settings.azure_openai_endpoint,
            api_key=self.settings.azure_openai_api_key,
            deployment=self.settings.azure_openai_deployment,
            api_version=self.settings.azure_openai_api_version,
        )

    def _initial_headline(self, request: DossierRequest, companies: list) -> str:
        if request.subject_type == "organization" and companies:
            company = companies[0]
            status = f", {company.company_status}" if company.company_status else ""
            return f"{company.company_name or request.name} ({company.company_number or 'number unavailable'}{status})"
        return f"Pre-meeting research dossier for {request.name}"

    def _initial_background(self, request: DossierRequest, evidence: list[dict[str, str]]) -> str | None:
        if evidence:
            first = evidence[0]["text"].replace("\n", " ")[:550]
            return first
        if request.meeting_purpose:
            return f"Meeting purpose: {request.meeting_purpose}"
        return None

    def _initial_company_profile(self, companies: list) -> str | None:
        if not companies:
            return None
        company = companies[0]
        bits = [company.company_name, company.company_type, company.company_status, company.address_snippet]
        return " | ".join(bit for bit in bits if bit)

    def _structured_evidence(self, officers: list, wikidata_entities: list, kruncher_research, kruncher_projects) -> list[dict[str, str]]:
        evidence: list[dict[str, str]] = []
        if kruncher_research:
            evidence.append({
                "title": "Kruncher person research",
                "url": "https://api.kruncher.ai/api/integration/research/person",
                "text": json.dumps(kruncher_research.model_dump(), ensure_ascii=False),
            })

        if kruncher_projects:
            evidence.append({
                "title": "Kruncher project search",
                "url": "https://api.kruncher.ai/api/integration/projects",
                "text": json.dumps(kruncher_projects.model_dump(), ensure_ascii=False),
            })

        for officer in officers:
            text = " | ".join(
                str(part)
                for part in [
                    officer.title,
                    officer.description,
                    f"appointments: {officer.appointment_count}" if officer.appointment_count is not None else None,
                    officer.address_snippet,
                ]
                if part
            )
            if text:
                evidence.append({"title": "Companies House officer search", "url": "https://find-and-update.company-information.service.gov.uk/", "text": text})

        for entity in wikidata_entities:
            text = " | ".join(str(part) for part in [entity.label, entity.description, ", ".join(entity.aliases)] if part)
            evidence.append({"title": f"Wikidata: {entity.label}", "url": entity.url, "text": text})
        return evidence
