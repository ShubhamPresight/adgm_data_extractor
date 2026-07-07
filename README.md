# ADGM Data Extractor API

Dockerized FastAPI service for building person or organization profile dictionaries. It accepts a name and subject type, uses the relevant search path for that subject, optionally asks Azure OpenAI to synthesize a structured profile, and returns confidence scores for every field.

## What it does

- Accepts `name` plus `subject_type` as `person` or `organization`.
- For `organization`, calls `https://api.company-information.service.gov.uk/search/companies` using a Companies House API key.
- For `person`, searches person-specific sources: Companies House officer search, Wikidata, and targeted public web queries for profile, AUM, assets, investments, roles, and affiliate companies.
- Runs only the subject-relevant search path, so person requests do not produce name-similar Companies House matches.
- Uses Azure OpenAI when credentials are configured or passed in the request.
- Returns a structured `profile` dictionary, per-field `confidence`, `overall_confidence`, sources, and warnings.
- Marks unverified KYC, AUM, and investment values as pending instead of inventing them.

## Quick start

Create `.env` from the example and add your credentials:

```bash
cp .env.example .env
```

Run with Docker Compose:

```bash
docker compose up --build
```

Open the API docs at:

```text
http://localhost:8000/docs
```

Health check:

```bash
curl http://localhost:8000/health
```

## Docker Modes

Build the reusable image:

```bash
docker build -t adgm-data-extractor:latest .
```

Run as an API server:

```bash
docker run --rm --env-file .env -p 8000:8000 adgm-data-extractor:latest
```

Run as an MCP stdio server:

```bash
docker run --rm -i --env-file .env adgm-data-extractor:latest python -m app.mcp_server
```

VS Code MCP configuration is included in `.vscode/mcp.json`. Build the Docker image first, then the MCP server named `adgm-data-extractor` can be started by MCP-capable clients.

## Helm Deployment

A Helm chart is available at `charts/adgm-data-extractor`. It defaults to the pushed image:

```text
docker-presight.g42.ae/presight-data-science/text/adgm-data-extractor:1.0.0
```

Install with inline secrets:

```bash
helm upgrade --install adgm-data-extractor charts/adgm-data-extractor \
  --namespace adgm-data-extractor \
  --create-namespace \
  --set secrets.data.COMPANIES_HOUSE_API_KEY='your-companies-house-key' \
  --set secrets.data.KRUNCHER_API_KEY='your-kruncher-key' \
  --set secrets.data.AZURE_OPENAI_ENDPOINT='https://your-resource.openai.azure.com' \
  --set secrets.data.AZURE_OPENAI_API_KEY='your-azure-key' \
  --set secrets.data.AZURE_OPENAI_DEPLOYMENT='your-deployment'
```

Or use an existing Kubernetes secret:

```bash
kubectl create secret generic adgm-data-extractor-secrets \
  --namespace adgm-data-extractor \
  --from-literal=COMPANIES_HOUSE_API_KEY='your-companies-house-key' \
  --from-literal=KRUNCHER_API_KEY='your-kruncher-key' \
  --from-literal=AZURE_OPENAI_ENDPOINT='https://your-resource.openai.azure.com' \
  --from-literal=AZURE_OPENAI_API_KEY='your-azure-key' \
  --from-literal=AZURE_OPENAI_DEPLOYMENT='your-deployment'

helm upgrade --install adgm-data-extractor charts/adgm-data-extractor \
  --namespace adgm-data-extractor \
  --create-namespace \
  --set secrets.create=false \
  --set secrets.existingSecret=adgm-data-extractor-secrets
```

Port-forward for a quick test:

```bash
kubectl port-forward svc/adgm-data-extractor 8000:80 -n adgm-data-extractor
curl 'http://localhost:8000/api/dossiers?name=Tookitaki&subject_type=organization'
```

## Configuration

All local credentials live in one git-ignored file:

```text
.env
```

Keep provider keys there for Companies House, Azure OpenAI, and Kruncher. The file is listed in `.gitignore` and should not be committed.

Interactive local setup:

```bash
scripts/configure_env.sh
```

This writes `.env` with `0600` permissions. Secret inputs are typed directly into the terminal and are not displayed.

Required for Companies House:

```text
COMPANIES_HOUSE_API_KEY=your-companies-house-key
```

Optional service auth:

```text
SERVICE_API_KEY=local-service-secret
```

When `SERVICE_API_KEY` is set, pass `X-API-Key` with every `/api/*` call.

Optional Azure OpenAI enrichment:

```text
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
AZURE_OPENAI_API_KEY=your-key
AZURE_OPENAI_API_VERSION=2024-06-01
AZURE_OPENAI_DEPLOYMENT=your-chat-deployment
```

You can also pass Azure OpenAI credentials per request in the `azure_openai` object. This is useful if the API should ask the user for credentials at runtime rather than storing them in `.env`.

Optional Kruncher enrichment:

```text
KRUNCHER_API_KEY=kruncher.your-key
KRUNCHER_BASE_URL=https://api.kruncher.ai
```

If Docker runs behind a TLS-inspecting corporate network and outbound HTTPS fails with certificate errors, set:

```text
ALLOW_INSECURE_TLS=true
```

Keep this off in normal environments.

Kruncher is used for:

- `person` requests that include `company_name`, via `/api/integration/research/person`.
- `organization` requests, via `/api/integration/projects?search=<name>&page=0&pageSize=20`.

For person enrichment, the API sends:

```json
{
  "fullName": "Isabel Ridad",
  "companyName": "Tookitaki",
  "type": "employee"
}
```

## Example request

Run the direct local example without Docker:

```bash
scripts/run_example.sh
```

Run the Kruncher person example:

```bash
NAME="Isabel Ridad" COMPANY_NAME="Tookitaki" PERSON_TYPE="employee" SUBJECT_TYPE="person" scripts/run_example.sh
```

Or call the API once the server is running:

```bash
curl -X POST http://localhost:8000/api/dossiers \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "OakNorth",
    "subject_type": "organization",
    "meeting_purpose": "Assess ADGM relationship and investment relevance"
  }'
```

The same examples can be called with GET query parameters when you do not need request-level Azure credentials:

```bash
curl 'http://localhost:8000/api/dossiers?name=Isabel%20Ridad&subject_type=person&company_name=Tookitaki&person_type=employee'
```

```bash
curl 'http://localhost:8000/api/dossiers?name=Alexandre%20Casin&subject_type=person&include_web_search=false'
```

```bash
curl 'http://localhost:8000/api/dossiers?name=Tookitaki&subject_type=organization'
```

With request-level Azure OpenAI credentials:

```bash
curl -X POST http://localhost:8000/api/dossiers \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "Isabel Ridad",
    "subject_type": "person",
    "company_name": "Tookitaki",
    "person_type": "employee",
    "azure_openai": {
      "endpoint": "https://your-resource.openai.azure.com",
      "api_key": "your-key",
      "deployment": "your-chat-deployment",
      "api_version": "2024-06-01"
    }
  }'
```

Example response shape:

```json
{
  "id": "b6f6f6e89c424f81b424d9f24576df83",
  "entity": {
    "name": "Angelo Moratti",
    "input_name": "Angelo Moratti",
    "type": "person",
    "summary": "Most probable concise summary from available evidence.",
    "known_roles": [],
    "aum": null,
    "assets": [],
    "investments": [],
    "affiliated_companies": [],
    "geography": [],
    "overall_confidence": 0.47
  },
  "profile": {
    "name": "Angelo Moratti",
    "type": "person",
    "headline": "Pre-meeting research dossier for Angelo Moratti",
    "profile_background": "...",
    "aum": null,
    "investments": [],
    "companies_house": [],
    "companies_house_officers": [],
    "wikidata": []
  },
  "confidence": {
    "name": { "score": 1.0, "reason": "Provided by request." },
    "profile_background": { "score": 0.72, "reason": "Derived from public web evidence and optional LLM synthesis; analyst review recommended." },
    "aum": { "score": 0.0, "reason": "Not found in available evidence." }
  },
  "overall_confidence": 0.47,
  "sources": [],
  "warnings": []
}
```

Use `entity` when you want the single best-guess JSON object without reasons. Use `profile`, `confidence`, and `sources` when you need audit details.

## API endpoints

- `GET /health` - liveness check.
- `GET /config/schema` - lists credential fields the UI or caller should request.
- `GET /api/dossiers` - builds the profile dictionary and confidence scores from query parameters.
- `POST /api/dossiers` - builds the profile dictionary and confidence scores.

## MCP Tools

The MCP server exposes:

- `research_entity` - research either a `person` or `organization`.
- `research_person_at_company` - research a person with company context, including Kruncher enrichment when configured.

Example MCP tool arguments:

```json
{
  "full_name": "Isabel Ridad",
  "company_name": "Tookitaki",
  "person_type": "employee"
}
```

## Notes

- The Companies House API key shown in your prototype should be treated as secret and placed in `.env`, not committed in code.
- Public web search can be disabled with `ENABLE_WEB_SEARCH=false`.
- Generated KYC fields are workflow placeholders. Sanctions, PEP, adverse media, UBO, source-of-wealth, AUM, and investment figures need analyst review and source confirmation.
