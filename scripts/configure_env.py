from getpass import getpass
from pathlib import Path


ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def read_existing() -> dict[str, str]:
    if not ENV_PATH.exists():
        return {}
    values: dict[str, str] = {}
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


def prompt_value(key: str, label: str, existing: dict[str, str], secret: bool = False, default: str | None = None) -> str:
    current = existing.get(key) or default or ""
    suffix = " [keep existing]" if current else ""
    prompt = f"{label}{suffix}: "
    value = getpass(prompt) if secret else input(prompt)
    return value.strip() or current


def dotenv_value(value: str) -> str:
    return value.replace("\n", "").replace("\r", "")


def main() -> None:
    existing = read_existing()
    print("Configure local .env. Secret inputs will not be displayed.")
    values = {
        "SERVICE_API_KEY": existing.get("SERVICE_API_KEY", ""),
        "COMPANIES_HOUSE_API_KEY": prompt_value(
            "COMPANIES_HOUSE_API_KEY",
            "Companies House API key",
            existing,
            secret=True,
        ),
        "ENABLE_WEB_SEARCH": existing.get("ENABLE_WEB_SEARCH", "true") or "true",
        "WEB_SEARCH_MAX_RESULTS": existing.get("WEB_SEARCH_MAX_RESULTS", "8") or "8",
        "WEB_FETCH_TIMEOUT_SECONDS": existing.get("WEB_FETCH_TIMEOUT_SECONDS", "12") or "12",
        "AZURE_OPENAI_ENDPOINT": prompt_value("AZURE_OPENAI_ENDPOINT", "Azure OpenAI endpoint", existing),
        "AZURE_OPENAI_API_KEY": prompt_value("AZURE_OPENAI_API_KEY", "Azure OpenAI API key", existing, secret=True),
        "AZURE_OPENAI_API_VERSION": prompt_value(
            "AZURE_OPENAI_API_VERSION",
            "Azure OpenAI API version",
            existing,
            default="2024-06-01",
        ),
        "AZURE_OPENAI_DEPLOYMENT": prompt_value("AZURE_OPENAI_DEPLOYMENT", "Azure OpenAI deployment name", existing),
        "KRUNCHER_API_KEY": prompt_value("KRUNCHER_API_KEY", "Kruncher API key", existing, secret=True),
        "KRUNCHER_BASE_URL": prompt_value("KRUNCHER_BASE_URL", "Kruncher base URL", existing, default="https://api.kruncher.ai"),
        "ALLOW_INSECURE_TLS": existing.get("ALLOW_INSECURE_TLS", "false") or "false",
        "OUTPUT_DIR": existing.get("OUTPUT_DIR", "/app/output") or "/app/output",
    }
    lines = [f"{key}={dotenv_value(value)}" for key, value in values.items()]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ENV_PATH.chmod(0o600)
    print(f"Wrote {ENV_PATH}")


if __name__ == "__main__":
    main()
