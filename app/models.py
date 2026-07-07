from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl, SecretStr, field_validator


SubjectType = Literal["person", "organization"]


class AzureOpenAICredentials(BaseModel):
    endpoint: HttpUrl
    api_key: SecretStr
    deployment: str
    api_version: str = "2024-06-01"


class DossierRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    subject_type: SubjectType
    company_name: str | None = Field(default=None, max_length=200)
    person_type: str | None = Field(default=None, max_length=80)
    meeting_purpose: str | None = Field(default=None, max_length=800)
    include_web_search: bool = True
    azure_openai: AzureOpenAICredentials | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class Source(BaseModel):
    title: str
    url: str
    snippet: str | None = None
    publisher: str | None = None


class CompaniesHouseCompany(BaseModel):
    company_name: str | None = None
    company_number: str | None = None
    company_status: str | None = None
    company_type: str | None = None
    date_of_creation: str | None = None
    address_snippet: str | None = None
    links: dict[str, Any] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)


class CompaniesHouseOfficer(BaseModel):
    title: str | None = None
    description: str | None = None
    address_snippet: str | None = None
    appointment_count: int | None = None
    date_of_birth: dict[str, Any] = Field(default_factory=dict)
    links: dict[str, Any] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)


class WikidataEntity(BaseModel):
    label: str
    description: str | None = None
    wikidata_id: str
    url: str
    aliases: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class KruncherPersonResearch(BaseModel):
    full_name: str
    company_name: str | None = None
    person_type: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class KruncherProjectSearch(BaseModel):
    search: str
    page: int = 0
    page_size: int = 20
    raw: dict[str, Any] = Field(default_factory=dict)


class Dossier(BaseModel):
    subject_name: str
    subject_type: SubjectType
    headline: str | None = None
    profile_background: str | None = None
    company_profile: str | None = None
    known_roles: list[str] = Field(default_factory=list)
    aum: str | None = None
    investments: list[str] = Field(default_factory=list)
    key_entities: list[str] = Field(default_factory=list)
    geography: list[str] = Field(default_factory=list)
    kyc_checks: list[str] = Field(default_factory=list)
    meeting_angles: list[str] = Field(default_factory=list)
    openers: list[str] = Field(default_factory=list)
    risks_or_gaps: list[str] = Field(default_factory=list)
    companies_house: list[CompaniesHouseCompany] = Field(default_factory=list)
    companies_house_officers: list[CompaniesHouseOfficer] = Field(default_factory=list)
    wikidata: list[WikidataEntity] = Field(default_factory=list)
    kruncher: KruncherPersonResearch | None = None
    kruncher_projects: KruncherProjectSearch | None = None
    sources: list[Source] = Field(default_factory=list)


class ConfidenceScore(BaseModel):
    score: float = Field(ge=0, le=1)
    reason: str


class DossierResponse(BaseModel):
    id: str
    entity: dict[str, Any]
    profile: dict[str, Any]
    confidence: dict[str, ConfidenceScore]
    overall_confidence: float = Field(ge=0, le=1)
    sources: list[Source] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
