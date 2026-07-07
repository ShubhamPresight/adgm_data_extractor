import httpx

from app.tls import enable_os_trust_store, httpx_verify
from app.models import WikidataEntity

enable_os_trust_store()


class WikidataClient:
    api_url = "https://www.wikidata.org/w/api.php"

    def __init__(self, timeout_seconds: int = 12) -> None:
        self.timeout_seconds = timeout_seconds

    async def search_person(self, name: str, limit: int = 3) -> tuple[list[WikidataEntity], str | None]:
        params = {
            "action": "wbsearchentities",
            "format": "json",
            "language": "en",
            "uselang": "en",
            "search": name,
            "limit": limit,
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True, verify=httpx_verify()) as client:
                response = await client.get(self.api_url, params=params, headers={"User-Agent": "adgm-data-extractor/0.1"})
        except httpx.HTTPError as exc:
            return [], f"Wikidata search failed: {exc.__class__.__name__}"

        if response.status_code >= 400:
            return [], f"Wikidata returned HTTP {response.status_code}: {response.text[:300]}"

        entities = []
        for item in response.json().get("search", [])[:limit]:
            wikidata_id = item.get("id")
            label = item.get("label")
            if not wikidata_id or not label:
                continue
            entities.append(
                WikidataEntity(
                    label=label,
                    description=item.get("description"),
                    wikidata_id=wikidata_id,
                    url=f"https://www.wikidata.org/wiki/{wikidata_id}",
                    aliases=item.get("aliases") or [],
                    raw=item,
                )
            )
        return entities, None