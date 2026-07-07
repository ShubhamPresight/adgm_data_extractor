from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status

from app.config import Settings, get_settings
from app.models import DossierRequest, DossierResponse
from app.profile_runner import build_profile_response

app = FastAPI(
    title="ADGM Data Extractor API",
    version="0.1.0",
    description="Builds person or organization profile dictionaries using Companies House, web discovery, Azure OpenAI, and confidence scoring.",
)


def require_service_key(settings: Settings = Depends(get_settings), x_api_key: str | None = Header(default=None)) -> None:
    if settings.service_api_key and x_api_key != settings.service_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing X-API-Key header")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/config/schema")
async def config_schema() -> dict:
    return {
        "required_for_companies_house": ["COMPANIES_HOUSE_API_KEY"],
        "optional_for_llm_enrichment": [
            "AZURE_OPENAI_ENDPOINT",
            "AZURE_OPENAI_API_KEY",
            "AZURE_OPENAI_DEPLOYMENT",
            "AZURE_OPENAI_API_VERSION",
        ],
        "optional_for_person_enrichment": [
            "KRUNCHER_API_KEY",
            "KRUNCHER_BASE_URL",
        ],
        "optional_for_organization_enrichment": [
            "KRUNCHER_API_KEY",
            "KRUNCHER_BASE_URL",
        ],
        "person_request_fields": [
            "name",
            "subject_type=person",
            "company_name",
            "person_type",
        ],
        "organization_request_fields": [
            "name",
            "subject_type=organization",
        ],
        "request_override": "Pass azure_openai in POST /api/dossiers to provide Azure OpenAI credentials per request.",
    }


@app.post("/api/dossiers", response_model=DossierResponse, dependencies=[Depends(require_service_key)])
async def create_dossier(request: DossierRequest, settings: Settings = Depends(get_settings)) -> DossierResponse:
    return await build_profile_response(request, settings)


@app.get("/api/dossiers", response_model=DossierResponse, dependencies=[Depends(require_service_key)])
async def get_dossier(
    name: Annotated[str, Query(min_length=2, max_length=200)],
    subject_type: Literal["person", "organization"],
    company_name: Annotated[str | None, Query(max_length=200)] = None,
    person_type: Annotated[str | None, Query(max_length=80)] = None,
    meeting_purpose: Annotated[str | None, Query(max_length=800)] = None,
    include_web_search: bool = True,
    settings: Settings = Depends(get_settings),
) -> DossierResponse:
    request = DossierRequest(
        name=name,
        subject_type=subject_type,
        company_name=company_name,
        person_type=person_type,
        meeting_purpose=meeting_purpose,
        include_web_search=include_web_search,
    )
    return await build_profile_response(request, settings)
