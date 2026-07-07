from uuid import uuid4

from app.config import Settings
from app.models import DossierRequest, DossierResponse
from app.services.dossier import DossierService


async def build_profile_response(request: DossierRequest, settings: Settings, response_id: str | None = None) -> DossierResponse:
    service = DossierService(settings)
    dossier, warnings = await service.build(request)
    profile, confidence, overall_confidence, entity = service.to_profile_response(dossier)
    return DossierResponse(
        id=response_id or uuid4().hex,
        entity=entity,
        profile=profile,
        confidence=confidence,
        overall_confidence=overall_confidence,
        sources=dossier.sources,
        warnings=warnings,
    )
