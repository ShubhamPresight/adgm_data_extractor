import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.models import DossierRequest
from app.profile_runner import build_profile_response


async def main() -> None:
    request = DossierRequest(
        name=os.getenv("NAME", "Alexandre Casin"),
        subject_type=os.getenv("SUBJECT_TYPE", "person"),
        company_name=os.getenv("COMPANY_NAME") or None,
        person_type=os.getenv("PERSON_TYPE") or None,
        meeting_purpose=os.getenv("MEETING_PURPOSE", "Build a confidence-scored profile for ADGM meeting preparation"),
    )
    response = await build_profile_response(request, get_settings(), response_id="local-example")
    print(json.dumps(response.model_dump(mode="json"), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())