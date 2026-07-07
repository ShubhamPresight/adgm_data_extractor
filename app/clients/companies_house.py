import certifi
import httpx

from app.tls import httpx_verify
from app.models import CompaniesHouseCompany, CompaniesHouseOfficer


class CompaniesHouseClient:
    base_url = "https://api.company-information.service.gov.uk"

    def __init__(self, api_key: str | None, timeout: int = 30) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def search_companies(self, query: str, limit: int = 5) -> tuple[list[CompaniesHouseCompany], str | None]:
        if not self.api_key:
            return [], "COMPANIES_HOUSE_API_KEY is not configured."

        try:
            verify = False if not httpx_verify() else certifi.where()
            async with httpx.AsyncClient(verify=verify, timeout=self.timeout) as client:
                response = await client.get(
                    f"{self.base_url}/search/companies",
                    params={"q": query, "items_per_page": limit},
                    auth=(self.api_key, ""),
                )
        except httpx.HTTPError as exc:
            return [], f"Companies House request failed: {exc.__class__.__name__}"

        if response.status_code >= 400:
            return [], f"Companies House returned HTTP {response.status_code}: {response.text[:300]}"

        payload = response.json()
        companies = [self._map_company(item) for item in payload.get("items", [])[:limit]]
        return companies, None

    async def search_officers(self, query: str, limit: int = 5) -> tuple[list[CompaniesHouseOfficer], str | None]:
        if not self.api_key:
            return [], "COMPANIES_HOUSE_API_KEY is not configured."

        try:
            verify = False if not httpx_verify() else certifi.where()
            async with httpx.AsyncClient(verify=verify, timeout=self.timeout) as client:
                response = await client.get(
                    f"{self.base_url}/search/officers",
                    params={"q": query, "items_per_page": limit},
                    auth=(self.api_key, ""),
                )
        except httpx.HTTPError as exc:
            return [], f"Companies House officer request failed: {exc.__class__.__name__}"

        if response.status_code >= 400:
            return [], f"Companies House officer search returned HTTP {response.status_code}: {response.text[:300]}"

        payload = response.json()
        officers = [self._map_officer(item) for item in payload.get("items", []) if self._matches_person_name(query, item)][:limit]
        return officers, None

    def _map_company(self, item: dict) -> CompaniesHouseCompany:
        address = item.get("address") or {}
        address_snippet = item.get("address_snippet")
        if not address_snippet and address:
            address_snippet = ", ".join(str(part) for part in address.values() if part)

        return CompaniesHouseCompany(
            company_name=item.get("title"),
            company_number=item.get("company_number"),
            company_status=item.get("company_status"),
            company_type=item.get("company_type"),
            date_of_creation=item.get("date_of_creation"),
            address_snippet=address_snippet,
            links=item.get("links") or {},
            raw=item,
        )

    def _map_officer(self, item: dict) -> CompaniesHouseOfficer:
        address = item.get("address") or {}
        address_snippet = item.get("address_snippet")
        if not address_snippet and address:
            address_snippet = ", ".join(str(part) for part in address.values() if part)

        return CompaniesHouseOfficer(
            title=item.get("title"),
            description=item.get("description"),
            address_snippet=address_snippet,
            appointment_count=item.get("appointment_count"),
            date_of_birth=item.get("date_of_birth") or {},
            links=item.get("links") or {},
            raw=item,
        )

    def _matches_person_name(self, query: str, item: dict) -> bool:
        title = str(item.get("title") or "").lower()
        tokens = [token.lower() for token in query.replace(",", " ").split() if len(token) > 2]
        if not tokens:
            return True
        surname = tokens[-1]
        return surname in title and any(token in title for token in tokens[:-1] or tokens)
