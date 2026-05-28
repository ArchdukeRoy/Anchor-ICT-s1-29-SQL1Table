# llm.py
# LLM integration layer for Project Anchor.
# Sends a plain-English query to Ollama and returns a SQL query + chart spec.
# The backend renders the chart server-side; the frontend receives a PNG image.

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

SYSTEM_PROMPT = f"""You are a data analyst for a conflict dashboard. Return a JSON object describing a chart query against this SQLite table:
{_EVENTS_SCHEMA}
Chart types:
  "line"         -- single series over time: include x_column and y_column
  "multi-line"   -- multiple series over time: include x_column and y_columns (array)
  "bar"          -- horizontal bar for rankings: include x_column and y_column
  "grouped-bar"  -- vertical grouped bars comparing categories: include x_column and y_columns (array)
  "stacked-area" -- stacked area showing composition over time: include x_column and y_columns (array)
  "scatter"      -- two numeric axes, one dot per row: include x_column and y_column
  "table"        -- raw data rows: include x_column and y_column

SQL rules: SELECT only, events table only, SQLite syntax, never reference aliases in WHERE/HAVING (use full expression), time-series ORDER BY period ASC, rankings ORDER BY count DESC LIMIT 20.
Return ONLY the JSON object. No explanation, no markdown, no code fences.

Examples:
{{"sql":"SELECT strftime('%Y-W%W',event_date) AS week,COUNT(*) AS n FROM events GROUP BY week ORDER BY week ASC","chart_type":"line","x_column":"week","y_column":"n","title":"Weekly Event Count"}}
{{"sql":"SELECT strftime('%Y-W%W',event_date) AS week,COUNT(*) AS events,SUM(num_mentions) AS mentions FROM events GROUP BY week ORDER BY week ASC","chart_type":"multi-line","x_column":"week","y_columns":["events","mentions"],"title":"Events vs Media Attention"}}
{{"sql":"SELECT actor1,COUNT(*) AS n FROM events WHERE actor1 IS NOT NULL GROUP BY actor1 ORDER BY n DESC LIMIT 20","chart_type":"bar","x_column":"actor1","y_column":"n","title":"Most Active Actors"}}
{{"sql":"SELECT cameo_code,SUM(CASE WHEN location LIKE '%Khartoum%' THEN 1 ELSE 0 END) AS khartoum,SUM(CASE WHEN location LIKE '%Darfur%' THEN 1 ELSE 0 END) AS darfur FROM events GROUP BY cameo_code ORDER BY khartoum+darfur DESC LIMIT 10","chart_type":"grouped-bar","x_column":"cameo_code","y_columns":["khartoum","darfur"],"title":"Event Types by Location"}}
{{"sql":"SELECT strftime('%Y-%m',event_date) AS month,SUM(CASE WHEN CAST(cameo_code AS INTEGER)>=18 THEN 1 ELSE 0 END) AS violent,SUM(CASE WHEN CAST(cameo_code AS INTEGER)<18 THEN 1 ELSE 0 END) AS nonviolent FROM events GROUP BY month ORDER BY month ASC","chart_type":"stacked-area","x_column":"month","y_columns":["violent","nonviolent"],"title":"Violent vs Non-Violent by Month"}}
{{"sql":"SELECT COUNT(*) AS n,ROUND(AVG(goldstein_scale),2) AS tone FROM events WHERE actor1 IS NOT NULL GROUP BY actor1 HAVING COUNT(*)>5 ORDER BY n DESC LIMIT 30","chart_type":"scatter","x_column":"n","y_column":"tone","title":"Actor Activity vs Hostility"}}
{{"sql":"SELECT event_date,actor1,actor2,location,cameo_description FROM events ORDER BY event_date DESC LIMIT 20","chart_type":"table","x_column":"event_date","y_column":"actor1","title":"Most Recent Events"}}"""

# ---------------------------------------------------------------------------
# Validation constants
# ---------------------------------------------------------------------------

VALID_CHART_TYPES = {"line", "multi-line", "bar", "grouped-bar", "stacked-area", "scatter", "table"}

_SINGLE_SERIES_TYPES = {"line", "bar", "scatter", "table"}
_MULTI_SERIES_TYPES  = {"multi-line", "grouped-bar", "stacked-area"}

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
    y_column (single-series) or y_columns (multi-series array).

    Raises
    ------
    ConnectionError  if Ollama is unreachable.
    ValueError       if the model returns invalid or unsafe JSON.
    """
    logger.info(f"[llm] Query: {query!r}")
    raw_response = _call_ollama(query)
    logger.info(f"[llm] Raw response: {raw_response!r}")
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
# Chart description generation (for Stable Diffusion image generation)
# ---------------------------------------------------------------------------

_DESCRIPTION_SYSTEM_PROMPT = """You are a data visualization expert. Given a user query, a chart title, and a sample of the data, write a detailed text prompt describing a chart image to be generated by an AI image generator.

Your description must include:
- The chart type (e.g. line chart, bar chart, scatter plot)
- The chart title
- The x-axis label and the actual values or range shown on the x-axis
- The y-axis label and the numerical range (min to max)
- Key visual features: where values peak, drop, general trend direction
- Visual style: white background, clean grid lines, labeled axes, professional data visualization

Write it as a concrete visual description, not a data analysis. Be specific about numbers and labels.
Return ONLY the description text, no explanation, no markdown."""


def generate_chart_description(query: str, title: str, rows: list) -> str:
    """
    Ask the LLM to write a detailed visual description of a chart for Stable Diffusion.
    Returns a plain-text description string.
    """
    if not rows:
        return f"A professional data visualization chart titled '{title}'. White background, clean grid lines, labeled axes."

    columns = list(rows[0].keys())
    sample = rows[:20]

    import json as _json
    user_message = (
        f"User query: {query}\n"
        f"Chart title: {title}\n"
        f"Columns: {columns}\n"
        f"Data sample ({len(sample)} of {len(rows)} rows):\n"
        f"{_json.dumps(sample, indent=2, default=str)}"
    )

    logger.info(f"[llm] Generating chart description for: {title!r}")
    raw = _call_ollama_text(user_message)
    description = raw.strip()
    logger.info(f"[llm] Chart description ({len(description)} chars): {description[:120]!r}...")
    return description


def _call_ollama_text(user_message: str) -> str:
    """Call Ollama expecting plain text output (not JSON)."""
    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": _DESCRIPTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        "stream": False,
        "options": {
            "num_ctx": 8192,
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


# ---------------------------------------------------------------------------
# Run directly for manual testing
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    result = call_llm("How has the number of events changed week by week?")
    print(result)
