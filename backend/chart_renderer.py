# chart_renderer.py
# Renders a list-of-dicts result set into a base64 PNG using matplotlib.
# Supports: line, multi-line, bar, grouped-bar, stacked-area, scatter, table.

import base64
import io
import logging

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

logger = logging.getLogger(__name__)


def render_chart(
    rows: list[dict],
    chart_type: str,
    x_column: str,
    title: str,
    y_column: str = "",
    y_columns: list[str] | None = None,
) -> str:
    """
    Render rows into a base64-encoded PNG string.

    Single-series charts (line, bar, scatter, table) use y_column.
    Multi-series charts (multi-line, grouped-bar, stacked-area) use y_columns.

    Returns
    -------
    Base64-encoded PNG string (no data-URI prefix).
    Missing columns and render errors produce an empty-state chart.
    """
    try:
        if not rows:
            return _empty_chart(title)

        cols_needed = ([x_column, y_column] if y_column else [x_column]) + (y_columns or [])
        missing = [c for c in cols_needed if c and c not in rows[0]]
        if missing:
            logger.warning(f"[renderer] Missing columns {missing}. Available: {list(rows[0].keys())}")
            return _empty_chart(title, f"Missing columns: {missing}")

        if chart_type == "multi-line":
            return _multi_line(rows, x_column, y_columns, title)
        elif chart_type == "grouped-bar":
            return _grouped_bar(rows, x_column, y_columns, title)
        elif chart_type == "stacked-area":
            return _stacked_area(rows, x_column, y_columns, title)
        elif chart_type == "bar":
            return _bar(rows, x_column, y_column, title)
        elif chart_type == "scatter":
            return _scatter(rows, x_column, y_column, title)
        elif chart_type == "table":
            return _table(rows, title)
        else:
            return _line(rows, x_column, y_column, title)

    except Exception as exc:
        logger.error(f"[renderer] Render failed: {exc}", exc_info=True)
        plt.close("all")
        return _empty_chart(title, str(exc))


# ---------------------------------------------------------------------------
# Chart implementations
# ---------------------------------------------------------------------------

def _line(rows, x_column, y_column, title):
    fig, ax = plt.subplots(figsize=(10, 5))
    x_labels = [str(r.get(x_column, "")) for r in rows]
    y_vals = [_to_float(r.get(y_column)) for r in rows]
    x_pos = list(range(len(x_labels)))
    ax.plot(x_pos, y_vals)
    step = max(1, len(x_labels) // 8)
    ax.set_xticks(x_pos[::step])
    ax.set_xticklabels(x_labels[::step], rotation=40, ha="right")
    ax.set_ylabel(y_column)
    ax.set_title(title)
    plt.tight_layout()
    return _to_base64(fig)


def _multi_line(rows, x_column, y_columns, title):
    fig, ax = plt.subplots(figsize=(10, 5))
    x_labels = [str(r.get(x_column, "")) for r in rows]
    x_pos = list(range(len(x_labels)))
    for yc in y_columns:
        ax.plot(x_pos, [_to_float(r.get(yc)) for r in rows], label=yc)
    step = max(1, len(x_labels) // 8)
    ax.set_xticks(x_pos[::step])
    ax.set_xticklabels(x_labels[::step], rotation=40, ha="right")
    ax.legend()
    ax.set_title(title)
    plt.tight_layout()
    return _to_base64(fig)


def _bar(rows, x_column, y_column, title):
    fig, ax = plt.subplots(figsize=(10, max(5, len(rows) * 0.35)))
    labels = [str(r.get(x_column, "")) for r in rows]
    values = [_to_float(r.get(y_column)) for r in rows]
    ax.barh(labels, values)
    ax.invert_yaxis()
    ax.set_xlabel(y_column)
    ax.set_title(title)
    plt.tight_layout()
    return _to_base64(fig)


def _grouped_bar(rows, x_column, y_columns, title):
    fig, ax = plt.subplots(figsize=(10, 5))
    x_labels = [str(r.get(x_column, "")) for r in rows]
    x = np.arange(len(x_labels))
    n = len(y_columns)
    width = 0.8 / n
    for i, yc in enumerate(y_columns):
        ax.bar(x + (i - n / 2 + 0.5) * width, [_to_float(r.get(yc)) for r in rows], width, label=yc)
    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, rotation=40, ha="right")
    ax.legend()
    ax.set_title(title)
    plt.tight_layout()
    return _to_base64(fig)


def _stacked_area(rows, x_column, y_columns, title):
    fig, ax = plt.subplots(figsize=(10, 5))
    x_labels = [str(r.get(x_column, "")) for r in rows]
    x_pos = list(range(len(x_labels)))
    ys = [[_to_float(r.get(yc)) for r in rows] for yc in y_columns]
    ax.stackplot(x_pos, ys, labels=y_columns)
    step = max(1, len(x_labels) // 8)
    ax.set_xticks(x_pos[::step])
    ax.set_xticklabels(x_labels[::step], rotation=40, ha="right")
    ax.legend(loc="upper left")
    ax.set_title(title)
    plt.tight_layout()
    return _to_base64(fig)


def _scatter(rows, x_column, y_column, title):
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.scatter([_to_float(r.get(x_column)) for r in rows], [_to_float(r.get(y_column)) for r in rows])
    ax.set_xlabel(x_column)
    ax.set_ylabel(y_column)
    ax.set_title(title)
    plt.tight_layout()
    return _to_base64(fig)


def _table(rows, title):
    columns = list(rows[0].keys()) if rows else []
    display_rows = rows[:30]
    cell_text = [[str(r.get(c, "")) for c in columns] for r in display_rows]
    fig_height = max(3, len(display_rows) * 0.35 + 1)
    fig, ax = plt.subplots(figsize=(12, fig_height))
    ax.axis("off")
    tbl = ax.table(cellText=cell_text, colLabels=columns, loc="center")
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(8)
    tbl.auto_set_column_width(col=list(range(len(columns))))
    ax.set_title(title, pad=12)
    plt.tight_layout()
    return _to_base64(fig)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _to_float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _to_base64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def _empty_chart(title: str, reason: str = "") -> str:
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.axis("off")
    msg = f"No data — {title}" if not reason else f"Could not render chart\n{reason}"
    ax.text(0.5, 0.5, msg, ha="center", va="center", fontsize=11, transform=ax.transAxes)
    return _to_base64(fig)
