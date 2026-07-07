from typing import Literal

from mcp.server.fastmcp import FastMCP

from app.config import get_settings
from app.models import DossierRequest
from app.profile_runner import build_profile_response


mcp = FastMCP("adgm-data-extractor")


@mcp.tool()
async def research_entity(
    name: str,
    subject_type: Literal["person", "organization"],
    company_name: str | None = None,
    person_type: str | None = None,
    meeting_purpose: str | None = None,
    include_web_search: bool = True,
) -> dict:
    """Research a person or organization and return compact entity details plus audit fields."""
    request = DossierRequest(
        name=name,
        subject_type=subject_type,
        company_name=company_name,
        person_type=person_type,
        meeting_purpose=meeting_purpose,
        include_web_search=include_web_search,
    )
    response = await build_profile_response(request, get_settings())
    return response.model_dump(mode="json")


@mcp.tool()
async def research_person_at_company(
    full_name: str,
    company_name: str,
    person_type: str = "employee",
    meeting_purpose: str | None = None,
    include_web_search: bool = True,
) -> dict:
    """Research a person with a company context, including Kruncher enrichment when configured."""
    request = DossierRequest(
        name=full_name,
        subject_type="person",
        company_name=company_name,
        person_type=person_type,
        meeting_purpose=meeting_purpose,
        include_web_search=include_web_search,
    )
    response = await build_profile_response(request, get_settings())
    return response.model_dump(mode="json")


if __name__ == "__main__":
    mcp.run()
