import argparse
import asyncio
import csv
import html
import json
import os
import re
import sys
import unicodedata
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from pathlib import Path
from typing import Any

import httpx
from ddgs import DDGS
from openai import AsyncAzureOpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.clients.web_search import WebDiscoveryClient
from app.config import Settings, get_settings
from app.models import DossierRequest, Source
from app.profile_runner import build_profile_response
from app.tls import enable_os_trust_store, httpx_verify


PROFILE_OVERRIDES: dict[str, Any] = {}


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Individual Biography - __BIO_NAME__</title>
  <style>
    :root {
      --page: #ffffff;
      --ink: #1f2937;
      --muted: #687284;
      --line: #dfe5ec;
      --soft: #f7f9fc;
      --blue: #1996e6;
      --blue-dark: #0878c7;
      --red: #c94545;
      --panel: #ffffff;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: #e9eef4;
      color: var(--ink);
      font-family: Arial, Helvetica, sans-serif;
    }

    .slide {
      width: 297mm;
      height: 210mm;
      background: var(--page);
      border: 1px solid #d7dde4;
      padding: 8mm 10mm 14mm;
      position: relative;
      overflow: hidden;
    }

    .header {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 14px;
      align-items: start;
    }

    h1 {
      margin: 0;
      color: #202936;
      font-size: 22px;
      line-height: 1.08;
      letter-spacing: 2px;
      font-weight: 900;
      text-transform: uppercase;
    }

    .recommended {
      border: 2px solid var(--blue);
      color: var(--blue-dark);
      border-radius: 22px;
      padding: 8px 16px 7px;
      font-size: 10px;
      line-height: 1;
      font-weight: 900;
      letter-spacing: 1.6px;
      text-transform: uppercase;
      white-space: nowrap;
    }

    .subtitle {
      margin-top: 10px;
      color: var(--muted);
      font-size: 12px;
      line-height: 1.28;
      max-width: 690px;
    }

    .subtitle strong { color: var(--blue-dark); font-weight: 900; }

    .section-title {
      margin-top: 14px;
      display: flex;
      align-items: center;
      gap: 10px;
      color: #242b36;
      font-size: 15px;
      line-height: 1;
      font-weight: 900;
      letter-spacing: 2.4px;
      text-transform: uppercase;
    }

    .num {
      width: 26px;
      height: 26px;
      border: 2px solid var(--blue);
      border-radius: 50%;
      display: grid;
      place-items: center;
      color: var(--blue-dark);
      font-size: 14px;
      font-weight: 900;
      flex: 0 0 auto;
      background: #fff;
    }

    .profile-grid {
      margin-top: 8px;
      display: grid;
      grid-template-columns: 34mm minmax(0, 1fr) 88mm;
      gap: 10px;
      min-height: 34mm;
    }

    .photo {
      border: 1.5px dashed #cfd6df;
      background: #f1f4f8;
      border-radius: 6px;
      height: 34mm;
      overflow: hidden;
      display: grid;
      place-items: center;
      text-align: center;
      color: #8c95a3;
      font-size: 12px;
      font-weight: 800;
      line-height: 1.35;
    }

    .photo img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }

    .photo-placeholder {
      width: 100%;
      height: 100%;
      display: grid;
      place-items: center;
      text-align: center;
    }

    .context-stack {
      display: grid;
      grid-template-rows: 1fr 1fr;
      gap: 10px;
      min-width: 0;
    }

    .box {
      border: 1.5px solid var(--line);
      border-radius: 5px;
      background: var(--panel);
      padding: 10px 12px;
      min-width: 0;
      overflow: hidden;
    }

    .line-copy {
      font-size: 12px;
      line-height: 1.3;
      color: var(--muted);
      white-space: normal;
    }

    .line-copy strong { color: #2b303a; font-weight: 900; }
    .line-copy em { color: #747d8c; font-style: italic; font-weight: 700; }
    sup { font-size: 9px; vertical-align: super; line-height: 0; }

    .wealth-box {
      display: grid;
      grid-template-columns: 37mm 1px minmax(0, 1fr);
      gap: 12px;
      align-items: center;
      min-width: 0;
    }

    .divider { height: 26mm; background: var(--line); }

    .wealth-value {
      color: var(--blue);
      font-size: 18px;
      line-height: 1.1;
      font-weight: 900;
      white-space: normal;
      overflow-wrap: break-word;
    }

    .wealth-label {
      margin-top: 8px;
      color: #575f6b;
      font-size: 11px;
      letter-spacing: 1.6px;
      font-weight: 900;
      text-transform: uppercase;
    }

    .wealth-source-title {
      color: #68717e;
      font-size: 11px;
      letter-spacing: 1.4px;
      font-weight: 900;
      text-transform: uppercase;
      margin-bottom: 8px;
    }

    .wealth-source-copy {
      color: #596371;
      font-size: 11px;
      line-height: 1.25;
      font-weight: 700;
      font-style: italic;
      white-space: normal;
    }

    .background-grid {
      margin-top: 9px;
      display: grid;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 12px;
    }

    .info-card {
      height: 54mm;
      border: 1.5px solid var(--line);
      border-radius: 5px;
      padding: 9px 10px 10px;
      overflow: hidden;
      background: #fff;
    }

    .card-title {
      margin: 0 0 7px;
      color: #303642;
      font-size: 11.8px;
      line-height: 1.2;
      font-weight: 900;
    }

    .info-card ul {
      margin: 0 0 0 17px;
      padding: 0;
      color: #747d8c;
      font-size: 10.4px;
      line-height: 1.32;
      font-weight: 700;
      font-style: italic;
    }

    .info-card li {
      padding-left: 2px;
      margin-bottom: 4px;
      white-space: normal;
    }

    .engagement-grid {
      margin-top: 9px;
      display: grid;
      grid-template-columns: minmax(0, 1fr) 88mm;
      gap: 12px;
    }

        .engagement-box {
            height: 30mm;
      border: 1.5px solid var(--line);
      border-radius: 5px;
      padding: 10px 10px;
      overflow: hidden;
    }

        .engagement-copy {
      color: #747d8c;
            font-size: 10.5px;
      font-style: italic;
      font-weight: 700;
      line-height: 1.35;
      white-space: normal;
    }

    .engagement-copy strong {
      color: #303642;
      font-style: normal;
      font-weight: 900;
      margin-right: 6px;
    }

    .red-copy strong { color: var(--red); }


    .footnotes {
      position: absolute;
      left: 10mm;
      right: 38mm;
      bottom: 4mm;
      color: #8f98a7;
      font-size: 7.5px;
      line-height: 1.25;
      font-weight: 700;
      max-height: 18px;
      overflow: hidden;
      white-space: normal;
    }

    .confidential {
      position: absolute;
      right: 10mm;
      bottom: 4mm;
      color: #b6bbc3;
      font-size: 9px;
      letter-spacing: 1.6px;
      font-weight: 900;
      text-transform: uppercase;
    }

    @media print {
      body { background: #fff; }
      @page { size: A4 landscape; margin: 0; }
      .slide { margin: 0; border: 0; }
    }
  </style>
</head>
<body>
  <main class="slide">
    <header class="header">
      <div>
        <h1>Individual Biography - __BIO_NAME__</h1>
        <div class="subtitle"><strong>__PRIMARY_ROLE__ at __ORGANIZATION__</strong>; __NET_WORTH_PHRASE__; __MEETING_REASON__</div>
      </div>
      <div class="recommended">Recommended Brief</div>
    </header>

    <section>
      <div class="section-title"><span class="num">1</span><span>Profile &amp; Meeting Context</span></div>
      <div class="profile-grid">
        <div class="photo">__PHOTO_BLOCK__</div>
        <div class="context-stack">
          <div class="box"><div class="line-copy"><strong>Quick bio</strong> <em>__QUICK_BIO__</em></div></div>
          <div class="box"><div class="line-copy"><strong>Purpose of meeting<sup>1</sup></strong> <em>__PURPOSE_OF_MEETING__</em></div></div>
        </div>
        <div class="box wealth-box">
          <div>
            <div class="wealth-value">__NET_WORTH_LABEL__</div>
            <div class="wealth-label">Total Net Worth<sup>2</sup></div>
          </div>
          <div class="divider"></div>
          <div>
            <div class="wealth-source-title">Source Of Wealth</div>
            <div class="wealth-source-copy">__SOURCE_OF_WEALTH__</div>
          </div>
        </div>
      </div>
    </section>

    <section>
      <div class="section-title"><span class="num">2</span><span>Background &amp; Relevance</span></div>
      <div class="background-grid">
        <div class="info-card">
                    <h2 class="card-title">Key biography facts</h2>
          <ul>
            __CAREER_ITEMS__
          </ul>
        </div>
        <div class="info-card">
          <h2 class="card-title">UAE / Abu Dhabi bridge</h2>
          <ul>
            __PERSONAL_ITEMS__
          </ul>
        </div>
        <div class="info-card">
                    <h2 class="card-title">Falcon Economy relevance</h2>
          <ul>
            __FALCON_ITEMS__
          </ul>
        </div>
      </div>
    </section>

    <section>
      <div class="section-title"><span class="num">3</span><span>Engagement Notes</span></div>
      <div class="engagement-grid">
                <div class="engagement-box"><div class="engagement-copy"><strong>Icebreakers</strong>__ICEBREAKERS__</div></div>
        <div class="engagement-box"><div class="engagement-copy red-copy"><strong>Red flags / Sanctions check<sup>3</sup></strong>__RED_FLAGS__</div></div>
      </div>
    </section>

    <div class="footnotes">1. __FOOTNOTE_1__ | 2. __FOOTNOTE_2__ | 3. __FOOTNOTE_3__</div>
    <div class="confidential">Confidential</div>
  </main>
</body>
</html>
"""


NORMALIZER_SYSTEM_PROMPT = """You are an ADGM Chairman intelligence briefer, not a biography writer.
Your job is to create a five-minute pre-meeting executive briefing that helps the Chairman know what matters, what to say, and where the opportunity may be.
Use only the provided JSON input. Do not browse, infer from prior knowledge, or invent personal facts.
Return one JSON object only, with no markdown, comments, or code fences.
Prefer specific, evidence-backed hooks over generic biography facts. If the evidence is thin, say exactly what must be confirmed and why it affects the meeting angle.
The output should answer: "What does the Chairman need to know five minutes before meeting this person, and what can he say that creates a meaningful connection?"
Do not treat AUM, company revenue, funding, follower count, or directorship counts as personal net worth.
OpenSanctions no match is not definitive clearance; FCA/register data is only a register result unless current status is explicit.
Nationality must be used only when explicitly evidenced. Otherwise use location or nationality-not-confirmed wording.
"""


NORMALIZER_USER_INSTRUCTIONS = """Create normalized JSON for a one-page Chairman briefing slide.
Required JSON shape:
{
  "source_fanout": {"query_person_name": "..."},
    "angle_discovery": {
        "profile_archetype": "motorsport executive | private capital principal | family office | luxury collector | founder | other",
        "most_relevant_themes": ["...", "...", "..."],
        "chairman_hook": "specific hook the Chairman can use",
        "business_opportunity": "specific ADGM or Abu Dhabi opportunity thesis",
        "uae_abu_dhabi_bridge": "direct UAE/Abu Dhabi link, or strongest evidence-backed bridge if no direct link is found",
        "latest_or_historical_signal": "the most useful recent or historical signal for the Chairman, not necessarily the newest item",
        "research_gaps_that_matter": ["..."]
    },
  "bio_information": {
    "name": "...",
    "primary_role": "...",
    "organization": "...",
    "nationality": null,
    "net_worth_label": "...",
    "portrait_src": null
  },
  "biography_slide": {
    "photo_block": "",
    "net_worth_phrase": "...",
    "meeting_reason": "...",
    "quick_bio": "...",
    "purpose_of_meeting": "...",
    "source_of_wealth": "...",
    "career_highlights": ["...", "...", "..."],
    "personal_life": ["...", "..."],
    "falcon_relevance": ["Motorsport & Mobility: what they have -> why it matters to Falcon Economy", "Wealth & Family Offices: what they have -> why it matters to Falcon Economy", "Luxury Tourism & Hospitality: what they have -> why it matters to Falcon Economy"],
    "icebreakers": " Yas angle: question -> so-what/action; Paddock angle: question -> so-what/action; Second-act angle: question -> so-what/action",
    "red_flags": " ...",
    "footnote_1": "...",
    "footnote_2": "...",
    "footnote_3": "..."
  },
  "data_quality_flags": []
}

Hard constraints:
- source_fanout.query_person_name and bio_information.name must refer to the requested person.
- Before writing the slide, perform angle_discovery: classify the person, identify the strongest Chairman hook, direct UAE/Abu Dhabi bridge, useful historical/news signal, and most relevant business opportunity.
- Do not write a Wikipedia-style summary. Each visible line must explain why the fact matters for this meeting.
- Use web evidence to look for direct Abu Dhabi/UAE/ADGM links, prior regional activity, ownership/sponsorship links, comparable initiatives in Saudi/Singapore/Qatar/Dubai, and latest or historically useful news.
- Recency is secondary to relevance: use a three-year-old strong Abu Dhabi bridge over a weak recent article.
- Subtitle fragments together must be at most 24 words after the role line.
- quick_bio max 38 words; purpose_of_meeting max 30 words; source_of_wealth max 24 words.
- career_highlights exactly 3 bullets, each max 34 words, and each should feel personal/specific (not generic CV prose): concrete hook + why it matters for this meeting.
- personal_life drives the visible "UAE / Abu Dhabi bridge" card: 2 to 3 bullets, max 22 words, covering direct UAE/Abu Dhabi link, regional history, or precise gap.
- If there is no direct Abu Dhabi link, write a bridge via a comparable market or event model and state that direct link is not evidenced.
- falcon_relevance exactly 3 bullets in this strict shape: [Pillar]: what they have -> so what for Falcon Economy.
- Each Falcon bullet must include a specific opportunity, precedent, market link, or replication angle; avoid generic labels like "explore partnerships".
- Do not use the literal label "Segment:"; prefer labels such as "Motorsport & Mobility:" and "Wealth & Family Offices:".
- icebreakers max 90 words total, 3 to 4 angle-led lines separated by semicolons, preferably labels such as "Yas angle", "Paddock angle", "Second-act angle", "Collector angle".
- Each icebreaker must be something the Chairman could actually say in the room, followed by a short "->" implication/action phrase.
- red_flags max 28 words and must mention sanctions plus adverse media/litigation/register context cautiously.
- footnotes max 18 words each and must explain markers 1, 2, and 3.
- net_worth_label must be an explicit verified personal/public estimate only, otherwise "Not publicly disclosed".
- net_worth_phrase must be "net worth not publicly disclosed" when net_worth_label is not a verified estimate.
- Preserve a valid person image URL from uploaded_enriched_profile_json or Kruncher when it is tied to the selected person.
- Do not put template guidance text in any visible field.
- If evidence is insufficient for a strong hook, write a precise gap such as "Confirm McLaren-Abu Dhabi touchpoints before using ownership angle".
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate ADGM biography HTML reports from a CSV.")
    parser.add_argument("--csv", default="output/ADGM_data.csv", help="Input CSV path.")
    parser.add_argument("--output-dir", default="output/biography_reports", help="Directory for HTML files.")
    parser.add_argument("--limit", type=int, default=None, help="Process only the first N matching rows.")
    parser.add_argument("--start-rank", type=int, default=None, help="Skip rows before this Overall Rank.")
    parser.add_argument("--include-all", action="store_true", help="Process rows even when Final Selection is not SELECT.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing HTML and JSON outputs.")
    parser.add_argument("--no-api", action="store_true", help="Use only CSV data, without API or LLM enrichment.")
    parser.add_argument("--skip-dossier-api", action="store_true", help="Skip the older dossier API enrichment but still use LLM, profile JSON, and web research.")
    parser.add_argument("--no-extra-web", action="store_true", help="Disable supplemental web evidence collection.")
    parser.add_argument("--web-provider", choices=["auto", "tavily", "ddgs", "none"], default="auto", help="Targeted web research provider.")
    parser.add_argument("--web-results-per-profile", type=int, default=8, help="Maximum targeted web sources per profile.")
    parser.add_argument("--profile-json-dir", default="output/profile_json", help="Existing enriched JSON folder to reuse photos/Kruncher payloads.")
    parser.add_argument("--overrides-file", default="output/profile_overrides.json", help="Optional JSON file with reusable profile image and wealth overrides.")
    parser.add_argument("--reuse-existing-web", action="store_true", help="Reuse web_payload from existing output data JSON before collecting new web evidence.")
    parser.add_argument("--web-timeout-seconds", type=int, default=45, help="Timeout for per-profile targeted web research.")
    parser.add_argument("--llm-timeout-seconds", type=int, default=180, help="Timeout for per-profile LLM normalization.")
    return parser.parse_args()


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
    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return folded


def slugify(value: str) -> str:
    value = ascii_fold(value).lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return value or "person"


def comparable_key(value: str) -> str:
    value = ascii_fold(value).lower()
    return re.sub(r"[^a-z0-9]+", "", value)


def compact_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def word_count(value: str) -> int:
    return len(re.findall(r"\b[\w'/&+-]+\b", value or ""))


def trim_words(value: str, limit: int, fallback: str) -> str:
    value = sanitize_visible_text(value or fallback)
    if word_count(value) <= limit:
        return value
    words = re.findall(r"\S+", value)
    trimmed = " ".join(words[:limit]).rstrip(" ,;:-")
    if ends_with_dangling_word(trimmed):
        trimmed = " ".join(trimmed.split()[:-1]).rstrip(" ,;:-")
    return ensure_sentence(trimmed or fallback)


def ensure_sentence(value: str) -> str:
    value = compact_spaces(value).rstrip(" ,;:")
    if not value:
        return "To be confirmed."
    if ends_with_dangling_word(value):
        value = " ".join(value.split()[:-1]).rstrip(" ,;:")
    if value[-1] not in ".?!":
        value += "."
    return value


def sanitize_visible_text(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
    replacements = {
        "\u2026": "",
        "...": "",
        "\u2013": " - ",
        "\u2014": " - ",
        "\u2212": "-",
        "\u00b9": "",
        "\u00b2": "",
        "\u00b3": "",
    }
    for old, new in replacements.items():
        value = value.replace(old, new)
    value = re.sub(r"\s*\[\d+\]", "", value)
    value = re.sub(r"\.\s*\.", ".", value)
    value = compact_spaces(value)
    forbidden = [
        "Current title & organisation",
        "3-4 milestone roles",
        "one-line objective",
        "2-3 conversation openers",
        "Strongly Recommended Style",
    ]
    for phrase in forbidden:
        value = value.replace(phrase, "To be confirmed")
    return value


def ends_with_dangling_word(value: str) -> bool:
    dangling = {
        "a",
        "an",
        "the",
        "and",
        "or",
        "with",
        "of",
        "for",
        "at",
        "to",
        "from",
        "before",
        "after",
        "because",
        "while",
        "including",
        "across",
        "abu",
        "premium",
    }
    words = re.findall(r"[A-Za-z]+", value.lower())
    return bool(words and words[-1] in dangling)


def html_text(value: Any) -> str:
    return html.escape(sanitize_visible_text(value), quote=True)


def row_to_source_table(row: dict[str, str]) -> dict[str, str]:
    return {key: value for key, value in row.items() if isinstance(value, str) and value.strip()}


def clean_person_name(row: dict[str, str]) -> str:
    return first_cell(row, ["Clean Name", "Name"], "To be confirmed")


def clean_company_name(row: dict[str, str]) -> str:
    for key in ["Clean Company", "Firm", "Associated Org Match"]:
        value = sanitize_company_name(cell(row, key))
        if value:
            return value
    return "To be confirmed"


def sanitize_company_name(value: str) -> str:
    value = compact_spaces(value)
    if not value:
        return ""
    if value.count("(") != value.count(")"):
        return ""
    value = re.sub(r"\s*\([^)]*\)", "", value)
    value = re.sub(r"\s+", " ", value).strip(" ,;:/-")
    return value


def clean_role(row: dict[str, str]) -> str:
    return first_cell(row, ["Role", "Category"], "To be confirmed")


def person_type(row: dict[str, str]) -> str:
    category = cell(row, "Category").lower()
    role = cell(row, "Role").lower()
    if "founder" in category or "founder" in role or "owner" in category or "principal" in category:
        return "founder"
    if "chair" in role or "ceo" in role or "president" in role:
        return "executive"
    return "employee"


def explicit_net_worth_label(row: dict[str, str]) -> str:
    override = wealth_override(row)
    if override:
        return override["label"]
    metric_type = first_cell(row, ["Verified Metric Type", "Financial Metric Type", "Financial Basis"]).lower()
    display = first_cell(row, ["Financial Scale Display", "Financial Metric", "Verified Assets / Portfolio / Revenue Detail"])
    verified_value = first_cell(row, ["Verified Net Worth Value", "Net Worth Value"])
    verified_currency = first_cell(row, ["Verified Net Worth Currency", "Net Worth Currency"])
    scale_marker = public_scale_marker(row)
    if "net worth" not in metric_type and "wealth" not in metric_type:
        if scale_marker:
            return f"Not publicly disclosed ({scale_marker})"
        return "Not publicly disclosed"
    if verified_value and verified_currency:
        return format_money(verified_value, verified_currency)
    if display:
        return trim_words(display, 10, "Not publicly disclosed").rstrip(".")
    if scale_marker:
        return f"Not publicly disclosed ({scale_marker})"
    return "Not publicly disclosed"


def public_scale_marker(row: dict[str, str]) -> str:
    candidates = [
        first_cell(row, ["Financial Scale Display"]),
        first_cell(row, ["Verified Assets / Portfolio / Revenue Detail"]),
        first_cell(row, ["Financial Metric"]),
    ]
    for raw in candidates:
        text = sanitize_visible_text(raw)
        if not text:
            continue
        if not re.search(r"\d", text):
            continue
        lowered = text.lower()
        if any(token in lowered for token in ["portfolio", "aum", "equity book", "assets", "revenue", "valuation", "filing"]):
            return trim_words(f"public scale: {text}", 9, "public scale available").rstrip(".")
    return ""


def format_money(value: str, currency: str) -> str:
    clean = value.replace(",", "").strip()
    try:
        number = float(clean)
    except ValueError:
        return f"{currency} {value}".strip()
    if number >= 1_000_000_000:
        amount = f"{number / 1_000_000_000:.2f}bn".rstrip("0").rstrip(".")
    elif number >= 1_000_000:
        amount = f"{number / 1_000_000:.0f}m"
    else:
        amount = f"{number:,.0f}"
    return f"{currency} {amount}".strip()


def same_person(candidate: str, expected: str) -> bool:
    candidate_tokens = name_tokens(candidate)
    expected_tokens = name_tokens(expected)
    if not candidate_tokens or not expected_tokens:
        return False
    if candidate_tokens == expected_tokens:
        return True
    candidate_joined = " ".join(candidate_tokens)
    expected_joined = " ".join(expected_tokens)
    if candidate_joined in expected_joined or expected_joined in candidate_joined:
        return True
    if candidate_tokens[-1] != expected_tokens[-1]:
        return False
    return bool(set(candidate_tokens[:-1]) & set(expected_tokens[:-1]))


def name_tokens(value: str) -> list[str]:
    titles = {"sir", "lord", "lady", "baron", "duke", "dame", "the", "hon", "dr"}
    value = ascii_fold(value).lower()
    tokens = re.findall(r"[a-z0-9]+", value)
    return [token for token in tokens if token not in titles and len(token) > 1]


def safe_rank(row: dict[str, str], fallback: int) -> int:
    try:
        return int(float(cell(row, "Overall Rank")))
    except ValueError:
        return fallback


def build_openai_client(settings: Settings) -> AsyncAzureOpenAI | None:
    if not all([settings.azure_openai_endpoint, settings.azure_openai_api_key, settings.azure_openai_deployment]):
        return None
    enable_os_trust_store()
    return AsyncAzureOpenAI(
        azure_endpoint=settings.azure_openai_endpoint.rstrip("/"),
        api_key=settings.azure_openai_api_key,
        api_version=settings.azure_openai_api_version,
        http_client=httpx.AsyncClient(timeout=httpx.Timeout(75.0, connect=10.0), verify=httpx_verify()),
    )


def load_settings_for_local_run() -> Settings:
    try:
        return get_settings()
    except OSError as exc:
        if "Read-only file system" not in str(exc) and "/app" not in str(exc):
            raise
        os.environ["OUTPUT_DIR"] = "output"
        get_settings.cache_clear()
        return get_settings()


def load_enriched_profile_json(row: dict[str, str], profile_json_dir: Path) -> dict[str, Any] | None:
    rank = safe_rank(row, 0)
    name = clean_person_name(row)
    path = profile_json_dir / f"{rank:02d}_{slugify(name)}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_existing_web_payload(json_path: Path) -> dict[str, Any] | None:
    if not json_path.exists():
        return None
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    web_payload = payload.get("web_payload") if isinstance(payload, dict) else None
    if not isinstance(web_payload, dict):
        return None
    sources = web_payload.get("sources")
    fetched = web_payload.get("fetched_evidence")
    if sources or fetched:
        web_payload["reused_from_existing_output"] = True
        return web_payload
    return None


def load_profile_overrides(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def override_entry(row: dict[str, str], section: str) -> dict[str, Any] | str | None:
    entries = PROFILE_OVERRIDES.get(section)
    if not isinstance(entries, dict):
        return None
    name = clean_person_name(row)
    keys = {name, cell(row, "Name")}
    normalized_targets = {comparable_key(value) for value in keys if value}
    for candidate, entry in entries.items():
        if comparable_key(str(candidate)) in normalized_targets or same_person(str(candidate), name):
            return entry
    return None


def wealth_override(row: dict[str, str]) -> dict[str, str] | None:
    entry = override_entry(row, "wealth_overrides")
    if not isinstance(entry, dict):
        return None
    label = sanitize_visible_text(entry.get("label"))
    if not label:
        return None
    return {
        "label": label,
        "basis": sanitize_visible_text(entry.get("basis")),
        "organization": sanitize_visible_text(entry.get("organization")),
    }


def profile_image_override(row: dict[str, str]) -> str | None:
    entry = override_entry(row, "profile_image_urls")
    if isinstance(entry, str) and is_https_url(entry):
        return entry
    return None


async def build_api_payload(row: dict[str, str], settings: Settings, response_id: str) -> dict[str, Any] | None:
    request = DossierRequest(
        name=clean_person_name(row),
        subject_type="person",
        company_name=clean_company_name(row) if clean_company_name(row) != "To be confirmed" else None,
        person_type=person_type(row),
        meeting_purpose=(
            f"Prepare an ADGM Chairman biography slide for Falcon Economy engagement with "
            f"{clean_person_name(row)} linked to {clean_company_name(row)}."
        ),
        include_web_search=True,
    )
    response = await build_profile_response(request, settings, response_id=response_id)
    return response.model_dump(mode="json")


def build_chairman_research_queries(row: dict[str, str]) -> list[dict[str, str]]:
    name = clean_person_name(row)
    company = clean_company_name(row)
    role = clean_role(row)
    notes = first_cell(row, ["Notes", "Events"], "")
    query_base = f'"{name}" "{company}"' if company else f'"{name}"'
    queries = [
        {"intent": "direct_abu_dhabi_link", "query": f'{query_base} Abu Dhabi UAE ADGM'},
        {"intent": "direct_falcon_adgm_link", "query": f'{query_base} "Falcon Economy" "Abu Dhabi"'},
        {"intent": "latest_relevant_news", "query": f'{query_base} latest news investment partnership'},
        {"intent": "historical_signal", "query": f'{query_base} history founder ownership investment sponsorship'},
        {"intent": "regional_precedent", "query": f'"{company}" Saudi Arabia Singapore Qatar Dubai Abu Dhabi partnership'},
        {"intent": "chairman_conversation_hook", "query": f'{query_base} interview philanthropy sports luxury family office'},
    ]
    combined_context = " ".join([role, notes, company]).lower()
    if any(token in combined_context for token in ["mclaren", "motorsport", "racing", "goodwood", "car", "automotive", "f1", "formula"]):
        queries.extend([
            {"intent": "motorsport_abu_dhabi_bridge", "query": f'{query_base} Yas Marina Abu Dhabi Grand Prix partnership'},
            {"intent": "motorsport_comparable_model", "query": f'"{company}" Saudi Arabia Singapore motorsport sponsorship event'},
        ])
    if any(token in combined_context for token in ["fund", "capital", "family office", "investment", "aum", "wealth"]):
        queries.extend([
            {"intent": "capital_adgm_bridge", "query": f'{query_base} ADGM Abu Dhabi fund family office investment'},
            {"intent": "capital_regional_precedent", "query": f'"{company}" Middle East sovereign wealth investor Abu Dhabi'},
        ])
    return queries


async def collect_extra_web(row: dict[str, str], settings: Settings, provider: str = "auto", max_results: int = 8) -> dict[str, Any]:
    if not settings.enable_web_search or provider == "none":
        return {"provider": "none", "queries": [], "sources": [], "fetched_evidence": [], "warning": "Web search disabled."}

    queries = build_chairman_research_queries(row)
    tavily_key = settings.tavily_api_key or os.getenv("TAVILY_API_KEY")
    if provider in {"auto", "tavily"} and tavily_key:
        payload = await collect_tavily_research(queries, max_results, settings.web_fetch_timeout_seconds, tavily_key)
        if payload.get("sources") or provider == "tavily":
            return payload

    if provider == "tavily":
        return {"provider": "tavily", "queries": queries, "sources": [], "fetched_evidence": [], "warning": "TAVILY_API_KEY is not configured."}

    return await collect_ddgs_research(row, queries, max_results, settings.web_fetch_timeout_seconds)


async def collect_tavily_research(queries: list[dict[str, str]], max_results: int, timeout_seconds: int, api_key: str) -> dict[str, Any]:
    sources: list[dict[str, Any]] = []
    fetched: list[dict[str, str]] = []
    seen: set[str] = set()
    selected_queries = prioritize_research_queries(queries, limit=max(3, min(6, max_results)))
    per_query = max(1, min(2, max_results // max(1, len(selected_queries)) + 1))
    try:
        async with httpx.AsyncClient(timeout=max(8, timeout_seconds), follow_redirects=True, verify=httpx_verify()) as client:
            for query_info in selected_queries:
                if len(sources) >= max_results:
                    break
                response = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": api_key,
                        "query": query_info["query"],
                        "search_depth": "basic",
                        "max_results": per_query,
                        "include_raw_content": False,
                    },
                )
                if response.status_code >= 400:
                    continue
                for item in response.json().get("results", []):
                    url = item.get("url")
                    if not url or url in seen:
                        continue
                    seen.add(url)
                    title = item.get("title") or url
                    content = item.get("content") or ""
                    sources.append({"title": title, "url": url, "snippet": item.get("content"), "intent": query_info["intent"]})
                    if content.strip():
                        fetched.append({"title": title, "url": url, "intent": query_info["intent"], "text": content[:2500]})
    except Exception as exc:
        return {"provider": "tavily", "queries": selected_queries, "sources": sources, "fetched_evidence": fetched, "warning": f"Tavily research failed: {exc}"}
    return {"provider": "tavily", "queries": selected_queries, "sources": sources, "fetched_evidence": fetched}


def prioritize_research_queries(queries: list[dict[str, str]], limit: int = 6) -> list[dict[str, str]]:
    priority = [
        "direct_abu_dhabi_link",
        "motorsport_abu_dhabi_bridge",
        "capital_adgm_bridge",
        "regional_precedent",
        "latest_relevant_news",
        "historical_signal",
        "chairman_conversation_hook",
        "motorsport_comparable_model",
        "capital_regional_precedent",
        "direct_falcon_adgm_link",
    ]
    by_intent = {query.get("intent"): query for query in queries}
    selected = [by_intent[intent] for intent in priority if intent in by_intent]
    for query in queries:
        if query not in selected:
            selected.append(query)
    return selected[:limit]


async def collect_ddgs_research(row: dict[str, str], queries: list[dict[str, str]], max_results: int, timeout_seconds: int) -> dict[str, Any]:
    try:
        sources = await asyncio.wait_for(
            asyncio.to_thread(search_ddgs_sync, row, queries, max_results, timeout_seconds),
            timeout=max(25, timeout_seconds * 3),
        )
    except Exception as exc:
        return {"provider": "ddgs", "queries": queries, "sources": [], "fetched_evidence": [], "warning": f"DDGS research failed: {exc}"}

    if not sources:
        sources = await collect_duckduckgo_html_research(row, queries, max_results, timeout_seconds)

    fetch_client = WebDiscoveryClient(max_results=max_results, timeout_seconds=timeout_seconds)
    try:
        fetched = await fetch_client.fetch_source_texts(sources, max_chars_per_source=2500)
    except Exception as exc:
        fetched = []
        return {
            "provider": "ddgs",
            "queries": queries,
            "sources": [source.model_dump() for source in sources],
            "fetched_evidence": fetched,
            "warning": f"DDGS fetch failed: {exc}",
        }
    return {"provider": "ddgs", "queries": queries, "sources": [source.model_dump() for source in sources], "fetched_evidence": fetched}


async def collect_duckduckgo_html_research(
    row: dict[str, str],
    queries: list[dict[str, str]],
    max_results: int,
    timeout_seconds: int,
) -> list[Source]:
    sources: list[Source] = []
    seen: set[str] = set()
    headers = {"User-Agent": "Mozilla/5.0"}
    async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True, verify=False, headers=headers) as client:
        for query_info in queries:
            if len(sources) >= max_results:
                break
            url = "https://html.duckduckgo.com/html/?" + urlencode({"q": query_info["query"]})
            try:
                response = await client.get(url)
            except Exception:
                continue
            if response.status_code >= 400:
                continue
            for title, result_url, snippet in parse_duckduckgo_html_results(response.text):
                if not result_url or result_url in seen or is_blocked_search_url(result_url):
                    continue
                if not source_matches_profile(row, title, result_url, snippet):
                    continue
                seen.add(result_url)
                sources.append(
                    Source(
                        title=title or result_url,
                        url=result_url,
                        snippet=snippet,
                        publisher=urlparse(result_url).netloc.lower().removeprefix("www."),
                    )
                )
                if len(sources) >= max_results:
                    break
    return sources


def parse_duckduckgo_html_results(markup: str) -> list[tuple[str, str, str | None]]:
    blocks = re.findall(r'<div class="result results_links results_links_deep web-result[\s\S]*?</div>\s*</div>', markup)
    results: list[tuple[str, str, str | None]] = []
    for block in blocks:
        link_match = re.search(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if not link_match:
            continue
        url = decode_duckduckgo_url(html.unescape(link_match.group(1)))
        title = strip_html(link_match.group(2))
        snippet_match = re.search(r'<a[^>]+class="result__snippet"[^>]*>([\s\S]*?)</a>', block)
        snippet = strip_html(snippet_match.group(1)) if snippet_match else None
        results.append((title, url, snippet))
    if results:
        return results
    for link, title in re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', markup):
        results.append((strip_html(title), decode_duckduckgo_url(html.unescape(link)), None))
    return results


def decode_duckduckgo_url(url: str) -> str:
    if url.startswith("//"):
        url = "https:" + url
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    if "uddg" in query and query["uddg"]:
        return unquote(query["uddg"][0])
    return url


def strip_html(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value)
    return compact_spaces(html.unescape(value))


def is_blocked_search_url(url: str) -> bool:
    domain = urlparse(url).netloc.lower().removeprefix("www.")
    return domain in {"duckduckgo.com", "google.com", "bing.com", "youtube.com", "facebook.com"}


def source_matches_profile(row: dict[str, str], title: str, url: str, snippet: str | None) -> bool:
    combined = f"{title} {snippet or ''} {url}".lower()
    tokens = name_tokens(clean_person_name(row))
    company = clean_company_name(row).lower()
    surname = tokens[-1] if tokens else ""
    first = tokens[0] if tokens else ""
    if first and surname and first in combined and surname in combined:
        return True
    if company and company in combined and (surname in combined or not surname):
        return True
    if company and any(word in combined for word in ["abu dhabi", "uae", "adgm", "saudi", "singapore", "qatar", "dubai"]):
        return True
    return False


def search_ddgs_sync(row: dict[str, str], queries: list[dict[str, str]], max_results: int, timeout_seconds: int) -> list[Source]:
    name = clean_person_name(row)
    company = clean_company_name(row).lower()
    surname = name_tokens(name)[-1] if name_tokens(name) else ""
    results: list[Source] = []
    seen: set[str] = set()
    per_query = max(1, min(3, max_results // max(1, len(queries)) + 1))
    try:
        ddgs = DDGS(verify=httpx_verify(), timeout=timeout_seconds)
    except TypeError:
        ddgs = DDGS(verify=httpx_verify())
    with ddgs:
        for query_info in queries:
            if len(results) >= max_results:
                break
            try:
                items = ddgs.text(query_info["query"], max_results=per_query)
            except Exception:
                continue
            for item in items:
                url = item.get("href") or item.get("url")
                if not url or url in seen:
                    continue
                combined = " ".join(str(item.get(key) or "") for key in ["title", "body", "href", "url"]).lower()
                if surname and surname not in combined and company and company not in combined:
                    continue
                seen.add(url)
                source = Source(
                    title=item.get("title") or url,
                    url=url,
                    snippet=item.get("body"),
                    publisher=re.sub(r"^www\.", "", re.sub(r"^https?://", "", url).split("/")[0]),
                )
                results.append(source)
                if len(results) >= max_results:
                    break
    return results


async def normalize_with_llm(
    row: dict[str, str],
    api_payload: dict[str, Any] | None,
    enriched_profile_payload: dict[str, Any] | None,
    web_payload: dict[str, Any],
    settings: Settings,
    client: AsyncAzureOpenAI | None,
) -> dict[str, Any]:
    if client is None:
        return build_fallback_normalized(row, api_payload, "Azure OpenAI client not configured.")

    source_payload = {
        "requested_person_name": clean_person_name(row),
        "requested_company_name": clean_company_name(row),
        "csv_source_table": row_to_source_table(row),
        "api_source_analyst": api_payload,
        "uploaded_enriched_profile_json": enriched_profile_payload,
        "web_evidence_extractor": web_payload,
        "direct_source_payload_schema_reference": "CSV columns plus API profile are source data; do not copy example names.",
    }
    try:
        completion = await client.chat.completions.create(
            model=settings.azure_openai_deployment,
            messages=[
                {"role": "system", "content": NORMALIZER_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": NORMALIZER_USER_INSTRUCTIONS + "\n\nINPUT JSON:\n" + json.dumps(source_payload, ensure_ascii=False),
                },
            ],
            response_format={"type": "json_object"},
            timeout=75.0,
        )
        content = completion.choices[0].message.content or "{}"
        normalized = json.loads(content)
    except Exception as exc:
        return build_fallback_normalized(row, api_payload, f"Normalizer failed: {exc}")

    if not is_fresh_identity(normalized, clean_person_name(row)):
        return build_fallback_normalized(row, api_payload, "Identity freshness gate rejected normalized payload.")
    return finalize_normalized(normalized, row, api_payload, enriched_profile_payload)


def is_fresh_identity(normalized: dict[str, Any], expected_name: str) -> bool:
    source_fanout = normalized.get("source_fanout") if isinstance(normalized, dict) else {}
    bio_information = normalized.get("bio_information") if isinstance(normalized, dict) else {}
    query_name = source_fanout.get("query_person_name") if isinstance(source_fanout, dict) else None
    bio_name = bio_information.get("name") if isinstance(bio_information, dict) else None
    names = [name for name in [query_name, bio_name] if isinstance(name, str) and name.strip()]
    return bool(names) and all(same_person(name, expected_name) for name in names)


def build_fallback_normalized(row: dict[str, str], api_payload: dict[str, Any] | None, reason: str) -> dict[str, Any]:
    name = clean_person_name(row)
    role = trim_words(clean_role(row), 8, "To be confirmed").rstrip(".")
    organization = trim_words(clean_company_name(row), 8, "To be confirmed").rstrip(".")
    net_worth = explicit_net_worth_label(row)
    net_worth_phrase = "net worth not publicly disclosed" if net_worth == "Not publicly disclosed" else f"estimated net worth {net_worth}"
    events = first_cell(row, ["Events", "Notes"], "Goodwood participation requires review")
    metric = first_cell(row, ["Verified Assets / Portfolio / Revenue Detail", "Financial Metric", "Financial Scale Display"])
    source_of_wealth = source_of_wealth_from_row(row)
    red_flags = red_flags_from_row(row)
    normalized = {
        "source_fanout": {"query_person_name": name},
        "bio_information": {
            "name": name,
            "primary_role": role,
            "organization": organization,
            "nationality": None,
            "net_worth_label": net_worth,
            "portrait_src": None,
        },
        "biography_slide": {
            "photo_block": "",
            "net_worth_phrase": net_worth_phrase,
            "meeting_reason": "Chairman opportunity brief",
            "quick_bio": ensure_sentence(trim_words(f"{role} at {organization}; use this brief to identify the strongest ADGM-relevant hook, not a generic biography", 38, "Profile details require review")),
            "purpose_of_meeting": ensure_sentence(trim_words("Identify one specific connection point and one ADGM opportunity worth testing in conversation", 30, "Assess ADGM relevance")),
            "source_of_wealth": source_of_wealth,
            "career_highlights": fallback_career(row),
            "personal_life": [
                "Direct UAE or Abu Dhabi link not yet evidenced; use this as a confirmation point.",
                trim_words(first_cell(row, ["Notes"], "Use public profile context as the bridge until regional evidence is verified"), 22, "Use public profile context as the bridge until regional evidence is verified"),
            ],
            "falcon_relevance": [
                "Motorsport & Mobility: Test whether Goodwood activity can anchor Abu Dhabi introductions.",
                "Wealth & Family Offices: Separate personal wealth from entity scale before pitching ADGM.",
                "Luxury Tourism & Hospitality: Use collector or event interests to open a differentiated conversation.",
            ],
            "icebreakers": " Connection: Which Goodwood or capital angle would make Abu Dhabi most relevant now?; Opportunity: Which activity elsewhere could be adapted through ADGM?",
            "red_flags": red_flags,
            "footnote_1": "Meeting purpose derived from CSV role, firm, and ADGM context.",
            "footnote_2": "Net worth shown only when the workbook gives a personal estimate.",
            "footnote_3": "Screening language is preliminary and requires analyst review.",
        },
        "data_quality_flags": [reason],
    }
    return finalize_normalized(normalized, row, api_payload, None)


def source_of_wealth_from_row(row: dict[str, str]) -> str:
    override = wealth_override(row)
    if override:
        basis = override.get("basis") or "profile override"
        return trim_words(f"Override basis: {basis}", 24, "Override basis: supplied estimate")
    metric_type = first_cell(row, ["Verified Metric Type", "Financial Metric Type", "Financial Basis"])
    metric_notes = first_cell(row, ["Verification Notes", "Financial Metric Notes", "Financial Metric"])
    category = cell(row, "Category").lower()
    if metric_notes:
        prefix = "Personal/family basis: " if any(token in category for token in ["founder", "owner", "principal"]) else "Entity basis: "
        return trim_words(prefix + metric_notes, 20, "Pending review - no public wealth source found")
    if metric_type:
        return trim_words(f"Entity basis: {metric_type}", 20, "Pending review - no public wealth source found")
    return "Pending review - no public wealth source found"


def red_flags_from_row(row: dict[str, str]) -> str:
    sanctions = first_cell(row, ["Sanctions/PEP"], "")
    if sanctions:
        return trim_words(f"Sanctions/adverse media: {sanctions}; register status requires analyst review", 24, "Screening requires analyst review")
    return "No sanctions match returned; adverse media, litigation, and register review still required."


def finalize_normalized(
    normalized: dict[str, Any],
    row: dict[str, str],
    api_payload: dict[str, Any] | None,
    enriched_profile_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    expected_name = clean_person_name(row)
    if not isinstance(normalized, dict):
        normalized = {}
    bio = normalized.setdefault("bio_information", {})
    slide = normalized.setdefault("biography_slide", {})
    source_fanout = normalized.setdefault("source_fanout", {})

    if not same_person(str(source_fanout.get("query_person_name", "")), expected_name):
        source_fanout["query_person_name"] = expected_name
    if not same_person(str(bio.get("name", "")), expected_name):
        bio["name"] = expected_name

    bio["primary_role"] = trim_words(bio.get("primary_role") or clean_role(row), 12, "To be confirmed").rstrip(".")
    bio["organization"] = trim_words(bio.get("organization") or clean_company_name(row), 8, "To be confirmed").rstrip(".")

    supplied_net_worth = sanitize_visible_text(bio.get("net_worth_label"))
    if not supplied_net_worth or supplied_net_worth.lower() in {"unknown", "n/a", "to be confirmed", "pending review"}:
        supplied_net_worth = explicit_net_worth_label(row)
    if supplied_net_worth.strip().lower() == "not publicly disclosed":
        scale_marker = public_scale_marker(row)
        if scale_marker:
            supplied_net_worth = f"Not publicly disclosed ({scale_marker})"
    if "aum" in supplied_net_worth.lower() or "revenue" in supplied_net_worth.lower() or "fund" in supplied_net_worth.lower():
        supplied_net_worth = explicit_net_worth_label(row)
    bio["net_worth_label"] = trim_words(supplied_net_worth, 14, "Not publicly disclosed").rstrip(".")

    if bio["net_worth_label"].lower().startswith("not publicly disclosed"):
        slide["net_worth_phrase"] = "net worth not publicly disclosed"
    else:
        slide["net_worth_phrase"] = trim_words(slide.get("net_worth_phrase") or f"estimated net worth {bio['net_worth_label']}", 10, f"estimated net worth {bio['net_worth_label']}").rstrip(".")

    slide["meeting_reason"] = normalize_meeting_reason(slide.get("meeting_reason"), row, normalized)
    enforce_subtitle_budget(bio, slide)
    slide["quick_bio"] = trim_words(slide.get("quick_bio"), 38, f"{bio['primary_role']} at {bio['organization']}; use meeting to confirm the strongest ADGM-relevant hook before raising capital or lifestyle angles")
    slide["purpose_of_meeting"] = trim_words(slide.get("purpose_of_meeting"), 30, "Identify the most specific ADGM opportunity and one connection point the Chairman can use immediately")
    override = wealth_override(row)
    if override:
        slide["source_of_wealth"] = trim_words(source_of_wealth_from_row(row), 24, "Override basis: supplied estimate")
    else:
        slide["source_of_wealth"] = trim_words(slide.get("source_of_wealth") or source_of_wealth_from_row(row), 24, "Pending review - no public wealth source found")
    slide["career_highlights"] = normalize_list(slide.get("career_highlights"), 3, 34, fallback_career(row))
    slide["personal_life"] = normalize_list(slide.get("personal_life"), 2, 22, fallback_personal(row), max_items=3)
    slide["falcon_relevance"] = normalize_falcon(slide.get("falcon_relevance"))
    slide["icebreakers"] = normalize_icebreakers(slide.get("icebreakers"))
    slide["red_flags"] = trim_words(slide.get("red_flags") or red_flags_from_row(row), 28, red_flags_from_row(row))
    slide["footnote_1"] = normalize_footnote(slide.get("footnote_1"), "Meeting purpose derived from source-backed role and ADGM context")
    if override:
        slide["footnote_2"] = normalize_footnote(f"Override: {override.get('basis') or 'supplied estimate'}; verify before external use", "Override estimate requires verification")
    else:
        slide["footnote_2"] = normalize_footnote(slide.get("footnote_2"), "Net worth shown only when supported by a personal public estimate")
    slide["footnote_3"] = normalize_footnote(slide.get("footnote_3"), "Screening is preliminary and requires analyst review")
    slide["photo_block"] = resolve_photo_block(normalized, row, api_payload, enriched_profile_payload)
    return normalized


def fallback_career(row: dict[str, str]) -> list[str]:
    organization = clean_company_name(row)
    events = first_cell(row, ["Events", "Notes"], "Goodwood evidence requires review")
    metric = first_cell(row, ["Verified Metric Type", "Financial Metric Type", "Financial Metric"], "Financial context pending review")
    role = clean_role(row)
    return [
        f"Known for {role} at {organization}; use decision authority and operating style as the first Chairman connection, before pitching structures.",
        f"Goodwood and track-side signal: {events}; use it as a personal access hook that can convert into Abu Dhabi engagement.",
        f"Scale marker: {metric}; treat this as institutional scope, not personal wealth, when framing any ADGM proposition.",
    ]


def normalize_meeting_reason(value: Any, row: dict[str, str], normalized: dict[str, Any]) -> str:
    text = sanitize_visible_text(value)
    fallback = f"Abu Dhabi opportunity with {clean_company_name(row)}" if clean_company_name(row) else "ADGM Chairman briefing"
    angle = normalized.get("angle_discovery", {}) if isinstance(normalized, dict) else {}
    if isinstance(angle, dict):
        bridge = sanitize_visible_text(angle.get("uae_abu_dhabi_bridge"))
        opportunity = sanitize_visible_text(angle.get("business_opportunity"))
        if bridge and "not evidenced" not in bridge.lower():
            fallback = trim_words(bridge, 8, fallback).rstrip(".")
        elif opportunity:
            fallback = trim_words(opportunity, 8, fallback).rstrip(".")
    text = trim_words(text or fallback, 10, fallback).rstrip(".")
    lowered = text.lower().strip()
    if not text or lowered.endswith(("'s abu dhabi", "’s abu dhabi", " abu", " with", " for", " to")):
        text = trim_words(fallback, 10, "ADGM Chairman briefing").rstrip(".")
    return text


def normalize_footnote(value: Any, fallback: str) -> str:
    text = sanitize_visible_text(value or fallback)
    text = re.sub(r"^\s*\d+\s*[:.)-]\s*", "", text)
    return trim_words(text, 18, fallback)


def fallback_personal(row: dict[str, str]) -> list[str]:
    notes = first_cell(row, ["Notes"], "Professional context remains the meeting basis")
    gaps = first_cell(row, ["Research Gaps"], "Public personal-life evidence pending review")
    return [
        "Direct UAE or Abu Dhabi link not yet evidenced; use this as a confirmation point.",
        f"Bridge hook: {notes}",
        f"Research gap: {gaps}",
    ]


def normalize_list(items: Any, min_items: int, word_limit: int, fallback: list[str], max_items: int | None = None) -> list[str]:
    if not isinstance(items, list):
        items = []
    cleaned = [ensure_sentence(trim_words(item, word_limit, "To be confirmed")) for item in items if sanitize_visible_text(item)]
    for item in fallback:
        if len(cleaned) >= min_items:
            break
        cleaned.append(ensure_sentence(trim_words(item, word_limit, "To be confirmed")))
    if max_items is None:
        max_items = min_items
    cleaned = cleaned[:max_items]
    while len(cleaned) < min_items:
        cleaned.append("To be confirmed.")
    return cleaned


def normalize_falcon(items: Any) -> list[str]:
    fallback = [
        "Motorsport & Mobility: Current racing/team ecosystem and sponsor network -> Falcon can anchor Yas-linked testing, hosting, and capital introductions around real operating activity.",
        "Wealth & Family Offices: Existing family-office or principal-capital platform -> Falcon can offer an ADGM-regulated Gulf base while preserving the current hub and strategy.",
        "Luxury Tourism & Hospitality: Collector/event credibility and repeat attendance patterns -> Falcon can structure an annual Abu Dhabi convening that repeatedly pulls HNW capital onshore.",
    ]
    fallback_labels = ["Motorsport & Mobility", "Wealth & Family Offices", "Luxury Tourism & Hospitality"]
    if not isinstance(items, list):
        items = []
    cleaned = []
    for index, raw in enumerate(items):
        value = trim_words(raw, 38, "ADGM: discuss practical relationship pathways -> Falcon relevance to be confirmed")
        if ":" not in value:
            value = "ADGM: " + value
        label, rest = value.split(":", 1)
        if label.strip().lower() in {"segment", "adgm", "falcon", "falcon economy", "adgm fit"}:
            label = fallback_labels[index % len(fallback_labels)]
        rest = trim_words(rest.strip(), 34, "Discuss practical relationship pathways -> Falcon relevance to be confirmed").rstrip(".")
        if "->" not in rest:
            rest = f"{rest} -> Falcon relevance to be confirmed"
        cleaned.append(trim_words(f"{label.strip()}: {rest}.", 42, fallback[index % len(fallback)]))
    for item in fallback:
        if len(cleaned) >= 3:
            break
        cleaned.append(item)
    return cleaned[:3]


def normalize_icebreakers(value: Any) -> str:
    fallback = (
        "Yas angle: Which Abu Dhabi race-week moment could become a deeper winter base? -> Discuss team logistics, hospitality, and ADGM capital structures; "
        "Paddock angle: Which co-driver or principal conversation best reflects your operating edge? -> Bridge into partnership design and investor quality; "
        "Second-act angle: Which late-career pivot best captures your long-horizon discipline? -> Connect to how ADGM builds durable multi-cycle platforms"
    )
    text = sanitize_visible_text(value)
    if not text:
        text = fallback
    parts = [part.strip() for part in text.split(";") if part.strip()]
    if not parts:
        parts = [segment.strip() for segment in fallback.split(";") if segment.strip()]
    labels = ["Yas angle", "Paddock angle", "Second-act angle", "Collector angle"]
    normalized_parts: list[str] = []
    for idx, part in enumerate(parts[:4]):
        segment = trim_words(part, 26, "Angle: question -> relevance")
        if ":" not in segment:
            segment = f"{labels[idx]}: {segment}"
        if "->" not in segment:
            segment = f"{segment} -> connect this to an ADGM next step"
        normalized_parts.append(segment.rstrip("."))
    while len(normalized_parts) < 3:
        normalized_parts.append(f"{labels[len(normalized_parts)]}: question -> connect this to an ADGM next step")
    return trim_words("; ".join(normalized_parts), 90, fallback)


def enforce_subtitle_budget(bio: dict[str, Any], slide: dict[str, Any]) -> None:
    if subtitle_word_count(bio, slide) <= 24:
        return
    bio["primary_role"] = compact_fragment(bio.get("primary_role"), 5, "Principal")
    bio["organization"] = compact_fragment(bio.get("organization"), 5, "Organization pending")
    if word_count(slide.get("net_worth_phrase", "")) > 5:
        slide["net_worth_phrase"] = "net worth not publicly disclosed"
    slide["meeting_reason"] = compact_fragment(slide.get("meeting_reason"), 3, "ADGM briefing")
    if subtitle_word_count(bio, slide) > 24:
        bio["primary_role"] = compact_fragment(bio.get("primary_role"), 4, "Principal")
        bio["organization"] = compact_fragment(bio.get("organization"), 4, "Organization pending")
        slide["meeting_reason"] = "ADGM briefing"


def subtitle_word_count(bio: dict[str, Any], slide: dict[str, Any]) -> int:
    text = f"{bio.get('primary_role', '')} at {bio.get('organization', '')}; {slide.get('net_worth_phrase', '')}; {slide.get('meeting_reason', '')}"
    return word_count(text)


def compact_fragment(value: Any, limit: int, fallback: str) -> str:
    text = sanitize_visible_text(value or fallback)
    text = re.sub(r"\s*\([^)]*\)", "", text).strip()
    if ";" in text and word_count(text) > limit:
        text = text.split(";", 1)[0].strip()
    return trim_words(text, limit, fallback).rstrip(".?!")


def resolve_photo_block(
    normalized: dict[str, Any],
    row: dict[str, str],
    api_payload: dict[str, Any] | None,
    enriched_profile_payload: dict[str, Any] | None,
) -> str:
    bio = normalized.get("bio_information", {}) if isinstance(normalized, dict) else {}
    slide = normalized.get("biography_slide", {}) if isinstance(normalized, dict) else {}
    expected_name = clean_person_name(row)

    override_src = profile_image_override(row)
    if is_https_url(override_src):
        return build_img(str(override_src), expected_name)

    photo_block = slide.get("photo_block") if isinstance(slide, dict) else ""
    src = extract_img_src(photo_block)
    if is_https_url(src):
        return build_img(src, expected_name)

    portrait_src = bio.get("portrait_src") if isinstance(bio, dict) else None
    if is_https_url(portrait_src):
        return build_img(str(portrait_src), expected_name)

    enriched_image = find_profile_image(enriched_profile_payload)
    if is_https_url(enriched_image):
        return build_img(str(enriched_image), expected_name)

    discovered = find_profile_image(api_payload)
    if is_https_url(discovered):
        return build_img(str(discovered), expected_name)

    return '<div class="photo-placeholder">PHOTO<br>head &amp; shoulders</div>'


def extract_img_src(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = re.search(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", value, flags=re.IGNORECASE)
    return match.group(1).strip() if match else None


def is_https_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("https://") and " " not in value and len(value) > 12


def build_img(src: str, name: str) -> str:
    return f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(name, quote=True)} headshot" />'


def find_profile_image(payload: Any) -> str | None:
    preferred_keys = {"profileimage", "profile_image", "portrait", "portrait_src", "headshot", "avatar", "photo", "image_url"}
    if isinstance(payload, dict):
        for key, value in payload.items():
            key_norm = re.sub(r"[^a-z_]", "", str(key).lower())
            if key_norm in preferred_keys and is_https_url(value):
                return str(value)
        for value in payload.values():
            found = find_profile_image(value)
            if found:
                return found
    elif isinstance(payload, list):
        for item in payload:
            found = find_profile_image(item)
            if found:
                return found
    return None


def render_html(normalized: dict[str, Any]) -> str:
    bio = normalized["bio_information"]
    slide = normalized["biography_slide"]
    replacements = {
        "__BIO_NAME__": html_text(bio.get("name")),
        "__PRIMARY_ROLE__": html_text(bio.get("primary_role")),
        "__ORGANIZATION__": html_text(bio.get("organization")),
        "__NET_WORTH_PHRASE__": html_text(slide.get("net_worth_phrase")),
        "__MEETING_REASON__": html_text(slide.get("meeting_reason")),
        "__PHOTO_BLOCK__": slide.get("photo_block") or '<div class="photo-placeholder">PHOTO<br>head &amp; shoulders</div>',
        "__QUICK_BIO__": html_text(slide.get("quick_bio")),
        "__PURPOSE_OF_MEETING__": html_text(slide.get("purpose_of_meeting")),
        "__NET_WORTH_LABEL__": html_text(bio.get("net_worth_label")),
        "__SOURCE_OF_WEALTH__": html_text(slide.get("source_of_wealth")),
        "__CAREER_ITEMS__": render_items(slide.get("career_highlights", [])),
        "__PERSONAL_ITEMS__": render_items(slide.get("personal_life", [])),
        "__FALCON_ITEMS__": render_items(slide.get("falcon_relevance", [])),
        "__ICEBREAKERS__": " " + html_text(slide.get("icebreakers")).lstrip(),
        "__RED_FLAGS__": " " + html_text(slide.get("red_flags")).lstrip(),
        "__FOOTNOTE_1__": html_text(slide.get("footnote_1")),
        "__FOOTNOTE_2__": html_text(slide.get("footnote_2")),
        "__FOOTNOTE_3__": html_text(slide.get("footnote_3")),
    }
    output = HTML_TEMPLATE
    for token, value in replacements.items():
        output = output.replace(token, value)
    validate_rendered_html(output)
    return output


def render_items(items: list[str]) -> str:
    return "\n            ".join(f"<li>{html_text(item)}</li>" for item in items)


def validate_rendered_html(output: str) -> None:
    unresolved = re.findall(r"__(?:[A-Z0-9_]+)__|{{[^}]+}}", output)
    if unresolved:
        raise ValueError(f"Rendered HTML contains unresolved placeholders: {unresolved[:5]}")
    if output.count('<main class="slide">') != 1:
        raise ValueError("Rendered HTML must contain exactly one slide.")
    if "<script" in output.lower():
        raise ValueError("Rendered HTML must not include JavaScript.")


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


async def process_row(
    row: dict[str, str],
    index: int,
    settings: Settings,
    client: AsyncAzureOpenAI | None,
    output_dir: Path,
    data_dir: Path,
    force: bool,
    no_api: bool,
    skip_dossier_api: bool,
    no_extra_web: bool,
    web_provider: str,
    web_results_per_profile: int,
    profile_json_dir: Path,
    reuse_existing_web: bool,
    web_timeout_seconds: int,
    llm_timeout_seconds: int,
) -> dict[str, Any]:
    rank = safe_rank(row, index)
    name = clean_person_name(row)
    report_id = f"{rank:02d}_{slugify(name)}"
    html_path = output_dir / f"{report_id}.html"
    json_path = data_dir / f"{report_id}.json"
    if html_path.exists() and json_path.exists() and not force:
        return {"rank": rank, "name": name, "status": "skipped", "html": str(html_path)}

    api_payload = None
    api_error = None
    enriched_profile_payload = load_enriched_profile_json(row, profile_json_dir)
    web_payload: dict[str, Any] = {"provider": "none", "queries": [], "sources": [], "fetched_evidence": []}
    if reuse_existing_web:
        web_payload = load_existing_web_payload(json_path) or web_payload
    try:
        if not no_api and not skip_dossier_api:
            api_payload = await build_api_payload(row, settings, report_id)
    except Exception as exc:
        api_error = f"API enrichment failed: {exc}"

    if not no_extra_web and not web_payload.get("reused_from_existing_output"):
        try:
            web_payload = await asyncio.wait_for(
                collect_extra_web(row, settings, provider=web_provider, max_results=web_results_per_profile),
                timeout=max(10, web_timeout_seconds),
            )
        except TimeoutError:
            web_payload = {
                "provider": web_provider,
                "queries": build_chairman_research_queries(row),
                "sources": [],
                "fetched_evidence": [],
                "warning": f"Targeted web research timed out after {web_timeout_seconds} seconds.",
            }

    try:
        normalized = await asyncio.wait_for(
            normalize_with_llm(row, api_payload, enriched_profile_payload, web_payload, settings, None if no_api else client),
            timeout=max(30, llm_timeout_seconds),
        )
    except TimeoutError:
        normalized = build_fallback_normalized(row, api_payload, f"Normalizer timed out after {llm_timeout_seconds} seconds.")
        normalized["biography_slide"]["photo_block"] = resolve_photo_block(normalized, row, api_payload, enriched_profile_payload)
    if api_error:
        normalized.setdefault("data_quality_flags", []).append(api_error)
    html_output = render_html(normalized)

    html_path.write_text(html_output, encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {
                "normalized_profile": normalized,
                "api_payload": api_payload,
                "enriched_profile_payload": enriched_profile_payload,
                "web_payload": web_payload,
                "csv_source_table": row_to_source_table(row),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {"rank": rank, "name": name, "status": "generated", "html": str(html_path), "json": str(json_path)}


async def run() -> None:
    global PROFILE_OVERRIDES
    args = parse_args()
    settings = load_settings_for_local_run()
    csv_path = Path(args.csv)
    output_dir = Path(args.output_dir)
    data_dir = output_dir / "data"
    profile_json_dir = Path(args.profile_json_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    PROFILE_OVERRIDES = load_profile_overrides(Path(args.overrides_file))

    rows = read_rows(csv_path, include_all=args.include_all, start_rank=args.start_rank)
    if args.limit is not None:
        rows = rows[: args.limit]

    client = None if args.no_api else build_openai_client(settings)
    manifest = []
    try:
        for index, row in enumerate(rows, start=1):
            print(f"[processing] {safe_rank(row, index)}: {clean_person_name(row)}", flush=True)
            result = await process_row(
                row=row,
                index=index,
                settings=settings,
                client=client,
                output_dir=output_dir,
                data_dir=data_dir,
                force=args.force,
                no_api=args.no_api,
                skip_dossier_api=args.skip_dossier_api,
                no_extra_web=args.no_extra_web,
                web_provider=args.web_provider,
                web_results_per_profile=args.web_results_per_profile,
                profile_json_dir=profile_json_dir,
                reuse_existing_web=args.reuse_existing_web,
                web_timeout_seconds=args.web_timeout_seconds,
                llm_timeout_seconds=args.llm_timeout_seconds,
            )
            manifest.append(result)
            print(f"[{result['status']}] {result['rank']}: {result['name']} -> {result['html']}", flush=True)
    finally:
        if client is not None:
            try:
                await asyncio.wait_for(client.close(), timeout=10)
            except Exception:
                pass

    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    generated = sum(1 for item in manifest if item["status"] == "generated")
    skipped = sum(1 for item in manifest if item["status"] == "skipped")
    print(f"Done. Generated {generated}; skipped {skipped}; output directory: {output_dir}", flush=True)


if __name__ == "__main__":
    asyncio.run(run())