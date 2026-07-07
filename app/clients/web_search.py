from urllib.parse import urlparse

import httpx
import trafilatura
from ddgs import DDGS

from app.tls import enable_os_trust_store, httpx_verify
from app.models import Source

enable_os_trust_store()


class WebDiscoveryClient:
    def __init__(self, max_results: int = 8, timeout_seconds: int = 12) -> None:
        self.max_results = max_results
        self.timeout_seconds = timeout_seconds

    async def search(self, name: str, subject_type: str) -> list[Source]:
        queries = self._queries(name, subject_type)
        results: list[Source] = []
        seen_urls: set[str] = set()

        with DDGS(verify=httpx_verify()) as ddgs:
            per_query_limit = max(2, self.max_results // max(1, len(queries)))
            for query in queries:
                for item in ddgs.text(query, max_results=per_query_limit):
                    url = item.get("href") or item.get("url")
                    if not url or url in seen_urls or not self._is_relevant_source(item, url, name, subject_type):
                        continue
                    seen_urls.add(url)
                    results.append(
                        Source(
                            title=item.get("title") or url,
                            url=url,
                            snippet=item.get("body"),
                            publisher=urlparse(url).netloc,
                        )
                    )
                    if len(results) >= self.max_results:
                        return results

        return results

    def _is_relevant_source(self, item: dict, url: str, name: str, subject_type: str) -> bool:
        blocked_domains = {
            "excel.cloud.microsoft",
            "www.microsoft.com",
            "web.whatsapp.com",
            "support.google.com",
            "www.youtube.com",
            "youtube.com",
            "forum.lowyat.net",
        }
        domain = urlparse(url).netloc.lower().removeprefix("www.")
        if domain in blocked_domains:
            return False

        if subject_type != "person":
            return True

        combined = " ".join(str(item.get(key) or "") for key in ["title", "body", "href", "url"]).lower()
        tokens = [token.lower() for token in name.replace(",", " ").split() if len(token) > 2]
        if not tokens:
            return True
        surname = tokens[-1]
        return surname in combined and any(token in combined for token in tokens[:-1] or tokens)

    def _queries(self, name: str, subject_type: str) -> list[str]:
        quoted = f'"{name}"'
        if subject_type == "person":
            return [
                f"{quoted} biography role company",
                f"{quoted} assets AUM net worth",
                f"{quoted} investments portfolio family office fund",
                f"{quoted} affiliate companies director founder",
                f"{quoted} Bloomberg Forbes Crunchbase LinkedIn",
            ]
        return [f"{quoted} organization profile AUM investments ownership"]

    async def fetch_source_texts(self, sources: list[Source], max_chars_per_source: int = 4000) -> list[dict[str, str]]:
        fetched: list[dict[str, str]] = []
        async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True, verify=httpx_verify()) as client:
            for source in sources:
                try:
                    response = await client.get(source.url)
                    if response.status_code >= 400:
                        continue
                    extracted = trafilatura.extract(response.text, url=source.url, include_comments=False, include_tables=False)
                    text = extracted or source.snippet or ""
                    if text.strip():
                        fetched.append({"title": source.title, "url": source.url, "text": text[:max_chars_per_source]})
                except Exception:
                    continue
        return fetched
