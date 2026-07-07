import argparse
import asyncio
import csv
import json
import os
import re
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.clients.kruncher import KruncherClient
from app.config import Settings, get_settings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate CSV + Kruncher profile JSON files.")
    parser.add_argument("--csv", default="output/ADGM_data.csv", help="Input CSV path.")
    parser.add_argument("--output-dir", default="output/profile_json", help="Directory for generated JSON files.")
    parser.add_argument("--limit", type=int, default=None, help="Process only the first N matching rows.")
    parser.add_argument("--start-rank", type=int, default=None, help="Skip rows before this Overall Rank.")
    parser.add_argument("--include-all", action="store_true", help="Process rows even when Final Selection is not SELECT.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing JSON outputs.")
    parser.add_argument("--concurrency", type=int, default=3, help="Maximum concurrent Kruncher calls.")
    return parser.parse_args()


def load_settings_for_local_run() -> Settings:
    try:
        return get_settings()
    except OSError as exc:
        if "Read-only file system" not in str(exc) and "/app" not in str(exc):
            raise
        os.environ["OUTPUT_DIR"] = "output"
        get_settings.cache_clear()
        return get_settings()


def cell(row: dict[str, str], key: str, default: str = "") -> str:
    value = row.get(key, default)
    return value.strip() if isinstance(value, str) else default


def first_cell(row: dict[str, str], keys: list[str], default: str = "") -> str:
    for key in keys:
        value = cell(row, key)
        if value:
            return value
    return default


def ascii_fold(value: str) -> str:
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")


def slugify(value: str) -> str:
    value = ascii_fold(value).lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return value or "person"


def compact_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def safe_rank(row: dict[str, str], fallback: int) -> int:
    try:
        return int(float(cell(row, "Overall Rank")))
    except ValueError:
        return fallback


def clean_person_name(row: dict[str, str]) -> str:
    return first_cell(row, ["Clean Name", "Name"], "To be confirmed")


def clean_role(row: dict[str, str]) -> str:
    return first_cell(row, ["Role", "Category"], "To be confirmed")


def sanitize_company_name(value: str) -> str:
    value = compact_spaces(value)
    if not value:
        return ""
    if value.count("(") != value.count(")"):
        return ""
    value = re.sub(r"\s*\([^)]*\)", "", value)
    value = value.split(";")[0]
    value = value.split("/")[0]
    return value.strip(" ,;:/-")


def clean_company_name(row: dict[str, str]) -> str:
    for key in ["Clean Company", "Firm", "Associated Org Match"]:
        value = sanitize_company_name(cell(row, key))
        if value:
            return value
    return ""


def person_type(row: dict[str, str]) -> str:
    category = cell(row, "Category").lower()
    role = cell(row, "Role").lower()
    if "founder" in category or "founder" in role or "owner" in category or "principal" in category:
        return "founder"
    if "chair" in role or "ceo" in role or "president" in role:
        return "executive"
    return "employee"


def non_empty_source_table(row: dict[str, str]) -> dict[str, str]:
    return {key: value.strip() for key, value in row.items() if isinstance(value, str) and value.strip()}


def split_urls(value: str) -> list[str]:
    if not value:
        return []
    parts = re.split(r"\s*[|;]\s*", value)
    return [part.strip() for part in parts if part.strip()]


def csv_profile(row: dict[str, str]) -> dict[str, Any]:
    return {
        "overall_rank": cell(row, "Overall Rank"),
        "final_selection": cell(row, "Final Selection"),
        "name": cell(row, "Name"),
        "clean_name": clean_person_name(row),
        "firm": cell(row, "Firm"),
        "clean_company": clean_company_name(row),
        "role": clean_role(row),
        "category": cell(row, "Category"),
        "events": cell(row, "Events"),
        "attendance_probability": cell(row, "Attendance probability"),
        "identity_match": cell(row, "Identity match"),
        "selection_score": cell(row, "Selection Score"),
        "priority_tier": cell(row, "Priority Tier"),
        "financial_metric": cell(row, "Financial Metric"),
        "financial_basis": cell(row, "Financial Basis"),
        "financial_source": cell(row, "Financial Source"),
        "financial_metric_type": cell(row, "Financial Metric Type"),
        "financial_scale_display": cell(row, "Financial Scale Display"),
        "verified_metric_type": cell(row, "Verified Metric Type"),
        "verified_metric_source_urls": split_urls(cell(row, "Verified Metric Source URLs")),
        "source_urls": split_urls(cell(row, "Source URLs")),
        "notes": cell(row, "Notes"),
        "research_gaps": cell(row, "Research Gaps"),
        "sanctions_pep": cell(row, "Sanctions/PEP"),
        "recommended_use": cell(row, "Recommended Use"),
        "verification_status": cell(row, "Verification Pass Status"),
        "verification_notes": cell(row, "Verification Notes"),
    }


def extract_kruncher_summary(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    data = raw.get("data")
    if isinstance(data, list):
        data = data[0] if data else {}
    if not isinstance(data, dict):
        data = raw
    summary_keys = [
        "kruncherEntityPersonId",
        "fullName",
        "roleInCompany",
        "companyName",
        "employeeType",
        "type",
        "profileImage",
        "linkedinUrl",
        "linkedinPermalink",
        "tags",
        "headline",
        "location",
        "country",
        "city",
    ]
    summary = {key: data.get(key) for key in summary_keys if data.get(key) not in (None, "", [])}
    metadata = raw.get("metadata")
    if metadata:
        summary["metadata"] = metadata
    return summary


def combined_profile(row: dict[str, str], kruncher_raw: dict[str, Any] | None, kruncher_warning: str | None) -> dict[str, Any]:
    csv_data = csv_profile(row)
    kruncher_summary = extract_kruncher_summary(kruncher_raw)
    return {
        "name": csv_data["clean_name"],
        "organization": csv_data["clean_company"] or csv_data["firm"],
        "role": kruncher_summary.get("roleInCompany") or csv_data["role"],
        "category": csv_data["category"],
        "profile_image": kruncher_summary.get("profileImage"),
        "linkedin_url": kruncher_summary.get("linkedinUrl"),
        "kruncher_full_name": kruncher_summary.get("fullName"),
        "kruncher_company_name": kruncher_summary.get("companyName"),
        "kruncher_employee_type": kruncher_summary.get("employeeType"),
        "events": csv_data["events"],
        "financial_metric": csv_data["financial_metric"],
        "financial_metric_type": csv_data["financial_metric_type"],
        "verified_metric_type": csv_data["verified_metric_type"],
        "source_urls": csv_data["source_urls"],
        "verified_metric_source_urls": csv_data["verified_metric_source_urls"],
        "notes": csv_data["notes"],
        "research_gaps": csv_data["research_gaps"],
        "sanctions_pep": csv_data["sanctions_pep"],
        "kruncher_warning": kruncher_warning,
    }


def read_rows(csv_path: Path, include_all: bool, start_rank: int | None) -> list[dict[str, str]]:
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    selected = []
    for index, row in enumerate(rows, start=1):
        rank = safe_rank(row, index)
        if start_rank is not None and rank < start_rank:
            continue
        if not include_all and cell(row, "Final Selection").upper() != "SELECT":
            continue
        selected.append(row)
    return selected


async def enrich_row(
    row: dict[str, str],
    index: int,
    kruncher: KruncherClient,
    output_dir: Path,
    force: bool,
    semaphore: asyncio.Semaphore,
) -> dict[str, Any]:
    rank = safe_rank(row, index)
    name = clean_person_name(row)
    company_name = clean_company_name(row)
    request_type = person_type(row)
    output_path = output_dir / f"{rank:02d}_{slugify(name)}.json"
    if output_path.exists() and not force:
        return {"rank": rank, "name": name, "status": "skipped", "file": str(output_path)}

    kruncher_payload = None
    kruncher_warning = None
    kruncher_status = "skipped"
    attempts: list[dict[str, Any]] = []
    request = {
        "fullName": name,
        "companyName": company_name or None,
        "type": request_type,
    }
    if not company_name:
        kruncher_warning = "Kruncher person research skipped because company_name is missing."
    else:
        async with semaphore:
            kruncher_result, kruncher_warning = await kruncher.research_person(name, company_name, request_type)
        attempts.append({"request": request, "warning": kruncher_warning, "success": bool(kruncher_result)})
        if not kruncher_result and request_type != "employee":
            fallback_request = {"fullName": name, "companyName": company_name, "type": "employee"}
            async with semaphore:
                kruncher_result, retry_warning = await kruncher.research_person(name, company_name, "employee")
            attempts.append({"request": fallback_request, "warning": retry_warning, "success": bool(kruncher_result)})
            if kruncher_result:
                kruncher_warning = None
                request = fallback_request
            elif retry_warning:
                kruncher_warning = retry_warning
        if kruncher_result:
            kruncher_payload = kruncher_result.raw
            kruncher_status = "success"
        elif kruncher_warning:
            kruncher_status = "warning"

    output = {
        "generated_for": name,
        "generated_at": datetime.now(UTC).isoformat(),
        "source_fanout": {
            "query_person_name": name,
            "query_company_name": company_name or None,
            "query_person_type": request_type,
        },
        "csv_profile": csv_profile(row),
        "kruncher": {
            "status": kruncher_status,
            "request": request,
            "attempts": attempts,
            "warning": kruncher_warning,
            "summary": extract_kruncher_summary(kruncher_payload),
            "raw": kruncher_payload,
        },
        "combined_profile": combined_profile(row, kruncher_payload, kruncher_warning),
        "csv_source_table": non_empty_source_table(row),
    }
    output_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"rank": rank, "name": name, "status": "generated", "file": str(output_path), "kruncher_status": kruncher_status}


async def run() -> None:
    args = parse_args()
    settings = load_settings_for_local_run()
    csv_path = Path(args.csv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    rows = read_rows(csv_path, include_all=args.include_all, start_rank=args.start_rank)
    if args.limit is not None:
        rows = rows[: args.limit]

    kruncher = KruncherClient(settings.kruncher_api_key, settings.kruncher_base_url, settings.web_fetch_timeout_seconds)
    semaphore = asyncio.Semaphore(max(1, args.concurrency))
    manifest = []
    for index, row in enumerate(rows, start=1):
        print(f"[processing] {safe_rank(row, index)}: {clean_person_name(row)}", flush=True)
        result = await enrich_row(row, index, kruncher, output_dir, args.force, semaphore)
        manifest.append(result)
        print(f"[{result['status']}] {result['rank']}: {result['name']} -> {result['file']}", flush=True)

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    generated = sum(1 for item in manifest if item["status"] == "generated")
    skipped = sum(1 for item in manifest if item["status"] == "skipped")
    successful_kruncher = sum(1 for item in manifest if item.get("kruncher_status") == "success")
    print(
        f"Done. Generated {generated}; skipped {skipped}; Kruncher success {successful_kruncher}; manifest: {manifest_path}",
        flush=True,
    )


if __name__ == "__main__":
    asyncio.run(run())