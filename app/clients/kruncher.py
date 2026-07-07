import json

import httpx

from app.tls import enable_os_trust_store, httpx_verify
from app.models import KruncherPersonResearch, KruncherProjectSearch

enable_os_trust_store()


class KruncherClient:
    def __init__(self, api_key: str | None, base_url: str = "https://api.kruncher.ai", timeout_seconds: int = 30) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def research_person(self, full_name: str, company_name: str | None, person_type: str | None) -> tuple[KruncherPersonResearch | None, str | None]:
        if not self.api_key:
            return None, "KRUNCHER_API_KEY is not configured."
        if not company_name:
            return None, "Kruncher person research requires company_name."

        payload = {
            "fullName": full_name,
            "companyName": company_name,
            "type": person_type or "employee",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True, verify=httpx_verify()) as client:
                response = await client.post(
                    f"{self.base_url}/api/integration/research/person",
                    headers={
                        "Authorization": self.api_key,
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            return None, f"Kruncher person research failed: {exc.__class__.__name__}"

        if response.status_code >= 400:
            return None, f"Kruncher returned HTTP {response.status_code}: {response.text[:300]}"

        try:
            raw = response.json()
        except json.JSONDecodeError:
            return None, "Kruncher returned non-JSON response."

        return KruncherPersonResearch(
            full_name=full_name,
            company_name=company_name,
            person_type=person_type or "employee",
            raw=raw if isinstance(raw, dict) else {"data": raw},
        ), None

    async def search_projects(self, search: str, page: int = 0, page_size: int = 20) -> tuple[KruncherProjectSearch | None, str | None]:
        if not self.api_key:
            return None, "KRUNCHER_API_KEY is not configured."

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True, verify=httpx_verify()) as client:
                response = await client.get(
                    f"{self.base_url}/api/integration/projects",
                    params={"search": search, "page": page, "pageSize": page_size},
                    headers={
                        "Authorization": self.api_key,
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError as exc:
            return None, f"Kruncher project search failed: {exc.__class__.__name__}"

        if response.status_code >= 400:
            return None, f"Kruncher project search returned HTTP {response.status_code}: {response.text[:300]}"

        try:
            raw = response.json()
        except json.JSONDecodeError:
            return None, "Kruncher project search returned non-JSON response."

        return KruncherProjectSearch(
            search=search,
            page=page,
            page_size=page_size,
            raw=raw if isinstance(raw, dict) else {"data": raw},
        ), None