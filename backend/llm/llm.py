# llm.py
# LLM integration layer for Project Anchor.
# Sends a plain-English query to Ollama and returns a SQL query + chart spec.

import json
import logging
import requests

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL = "gemma3:4b"
OLLAMA_TIMEOUT = 120

# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------

_EVENTS_SCHEMA = """
Table: events
Columns:
  event_date        TEXT     -- ISO date string, YYYY-MM-DD
  cameo_code        TEXT     -- CAMEO action code e.g. "14" (protest), "18" (assault)
  cameo_description TEXT     -- human-readable description of the CAMEO code
  actor1            TEXT     -- primary actor name
  actor2            TEXT     -- secondary actor name
  country           TEXT     -- country code, e.g. "SU" for Sudan
  location          TEXT     -- full location name
  latitude          REAL
  longitude         REAL
  goldstein_scale   REAL     -- conflict tone, -10 (most hostile) to +10 (most cooperative)
  num_mentions      INTEGER  -- number of media sources that mentioned this event
  source_url        TEXT
"""

# The system prompt teaches the model the schema, chart vocabulary, and SQL dialect
# so every response is a ready-to-execute JSON spec rather than a prose explanation.
SYSTEM_PROMPT = f"""You are a data analyst for a conflict dashboard. Return a JSON object describing a chart query against this SQLite table:
{_EVENTS_SCHEMA}
Chart types: "line" (single series over time), "multi-line" (multiple series over time), "bar" (ranking), "grouped-bar" (compare categories), "stacked-area" (composition over time), "scatter" (two numeric axes), "table" (raw rows).
Single-series charts (line, bar, scatter, table): include x_column and y_column.
Multi-series charts (multi-line, grouped-bar, stacked-area): include x_column and y_columns (array).
SQL rules: SELECT only, events table only, SQLite syntax, never reference aliases in WHERE/HAVING (use full expression), time-series ORDER BY period ASC, rankings ORDER BY count DESC LIMIT 20.
Return ONLY the JSON. No explanation, no markdown.

Examples:
{{"sql":"SELECT strftime('%Y-W%W',event_date) AS week,COUNT(*) AS n FROM events GROUP BY week ORDER BY week ASC","chart_type":"line","x_column":"week","y_column":"n","title":"Weekly Event Count"}}
{{"sql":"SELECT actor1,COUNT(*) AS n FROM events WHERE actor1 IS NOT NULL GROUP BY actor1 ORDER BY n DESC LIMIT 20","chart_type":"bar","x_column":"actor1","y_column":"n","title":"Most Active Actors"}}
{{"sql":"SELECT strftime('%Y-W%W',event_date) AS week,COUNT(*) AS events,SUM(num_mentions) AS mentions FROM events GROUP BY week ORDER BY week ASC","chart_type":"multi-line","x_column":"week","y_columns":["events","mentions"],"title":"Events vs Media Attention"}}
{{"sql":"SELECT cameo_code,SUM(CASE WHEN location LIKE '%Khartoum%' THEN 1 ELSE 0 END) AS khartoum,SUM(CASE WHEN location LIKE '%Darfur%' THEN 1 ELSE 0 END) AS darfur FROM events GROUP BY cameo_code ORDER BY khartoum+darfur DESC LIMIT 10","chart_type":"grouped-bar","x_column":"cameo_code","y_columns":["khartoum","darfur"],"title":"Event Types by Location"}}
{{"sql":"SELECT strftime('%Y-%m',event_date) AS month,SUM(CASE WHEN CAST(cameo_code AS INTEGER)>=18 THEN 1 ELSE 0 END) AS violent,SUM(CASE WHEN CAST(cameo_code AS INTEGER)<18 THEN 1 ELSE 0 END) AS nonviolent FROM events GROUP BY month ORDER BY month ASC","chart_type":"stacked-area","x_column":"month","y_columns":["violent","nonviolent"],"title":"Violent vs Non-Violent by Month"}}
{{"sql":"SELECT COUNT(*) AS n,ROUND(AVG(goldstein_scale),2) AS tone FROM events WHERE actor1 IS NOT NULL GROUP BY actor1 HAVING COUNT(*)>5 ORDER BY n DESC LIMIT 30","chart_type":"scatter","x_column":"n","y_column":"tone","title":"Actor Activity vs Hostility"}}"""

# ---------------------------------------------------------------------------
# Validation constants
# ---------------------------------------------------------------------------

VALID_CHART_TYPES = {"line", "multi-line", "bar", "grouped-bar", "stacked-area", "scatter", "table"}

_SINGLE_SERIES_TYPES = {"line", "bar", "scatter", "table"}
_MULTI_SERIES_TYPES  = {"multi-line", "grouped-bar", "stacked-area"}

# Keyword blacklist prevents the LLM from accidentally emitting destructive or
# schema-inspection SQL even though _validate_spec already requires a SELECT.
_FORBIDDEN_KEYWORDS = {
    "drop", "delete", "insert", "update", "create", "alter",
    "attach", "detach", "pragma", "execute", "exec",
}

# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def call_llm(query: str) -> dict:
    """
    Send a plain-English query to Ollama and return a parsed chart spec dict.

    Returns
    -------
    dict with keys: sql, chart_type, x_column, title, and either
    y_column (single-series) or y_columns (multi-series).

    Raises
    ------
    ConnectionError  if Ollama is unreachable.
    ValueError       if the model returns invalid or unsafe JSON.
    """
    logger.info(f"[llm] Sending query to Ollama: {query!r}")
    raw_response = _call_ollama(query)
    logger.info(f"[llm] Raw response from Ollama: {raw_response!r}")
    spec = _parse_response(raw_response)
    logger.info(f"[llm] Parsed spec: {spec}")
    _validate_spec(spec)
    return spec


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _call_ollama(query: str) -> str:
    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": query},
        ],
        "stream": False,
        # format: "json" constrains the model's token sampler to valid JSON,
        # reducing parse failures even when the model is uncertain.
        "format": "json",
        "options": {
            "num_ctx": 4096,
            "num_predict": 1024,
        },
    }

    try:
        response = requests.post(url, json=payload, timeout=OLLAMA_TIMEOUT)
        response.raise_for_status()
    except requests.exceptions.ConnectionError as e:
        raise ConnectionError(
            f"Could not connect to Ollama at {OLLAMA_BASE_URL}. Is Ollama running? Error: {e}"
        )
    except requests.exceptions.Timeout:
        raise ConnectionError(f"Ollama request timed out after {OLLAMA_TIMEOUT} seconds.")
    except requests.exceptions.HTTPError as e:
        raise ConnectionError(f"Ollama returned an error: {e}")

    try:
        return response.json()["message"]["content"]
    except (KeyError, ValueError) as e:
        raise ValueError(f"Unexpected Ollama response structure: {response.text!r}") from e


def _parse_response(raw: str) -> dict:
    cleaned = raw.strip()
    # Some models wrap JSON in markdown fences (```json ... ```) even when
    # format=json is set, so strip fences before parsing.
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(
            line for line in lines
            if not line.strip().startswith("```")
        ).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM returned invalid JSON. Raw: {raw!r}. Error: {e}")


def _validate_spec(spec: dict) -> None:
    base_required = {"sql", "chart_type", "x_column", "title"}
    missing = base_required - set(spec.keys())
    if missing:
        raise ValueError(f"LLM response missing required fields: {missing}. Got: {spec}")

    chart_type = spec["chart_type"]
    if chart_type not in VALID_CHART_TYPES:
        raise ValueError(
            f"LLM returned unknown chart_type: {chart_type!r}. "
            f"Valid types: {VALID_CHART_TYPES}"
        )

    if chart_type in _MULTI_SERIES_TYPES:
        if "y_columns" not in spec or not isinstance(spec["y_columns"], list) or len(spec["y_columns"]) == 0:
            raise ValueError(
                f"chart_type '{chart_type}' requires y_columns (non-empty array). Got: {spec}"
            )
    else:
        if "y_column" not in spec:
            raise ValueError(
                f"chart_type '{chart_type}' requires y_column. Got: {spec}"
            )

    sql_lower = spec["sql"].strip().lower()
    if not sql_lower.startswith("select"):
        raise ValueError(f"LLM SQL must be a SELECT statement. Got: {spec['sql']!r}")

    for keyword in _FORBIDDEN_KEYWORDS:
        if keyword in sql_lower:
            raise ValueError(f"LLM SQL contains forbidden keyword '{keyword}': {spec['sql']!r}")


# ---------------------------------------------------------------------------
# Run directly for manual testing
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    result = call_llm("How has the number of events changed week by week?")
    print(result)
