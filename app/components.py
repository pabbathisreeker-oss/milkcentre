"""Shared DairyFlow UI components and feedback helpers (no per-page CSS)."""

from __future__ import annotations

import html
from decimal import Decimal
from typing import Any, Mapping

import pandas as pd
import streamlit as st

from app.dashboard_cache import clear_dashboard_cache
from app.illustrations import JUG_EMPTY_SVG
from app.theme import TOKENS, inject_theme
from database import ConnectionCheckResult, verify_connection
from services.base import ServiceResult

# Strictly semantic status mapping:
# amber = draft/pending, blue = finalized/open, green = paid/active,
# red = overdue/void/reversed/error/cancelled, grey = closed/inactive.
_STATUS_MAP: dict[str, tuple[str, str]] = {
    "DRAFT": ("Draft", "amber"),
    "PENDING_CREDIT": ("Pending Credit", "amber"),
    "PENDING_REFUND": ("Pending Refund", "amber"),
    "PARTIALLY_PAID": ("Partially Paid", "amber"),
    "PARTIALLY_SETTLED": ("Partially Settled", "amber"),
    "PARTIAL": ("Partial", "amber"),
    "FINALIZED": ("Finalized", "blue"),
    "OPEN": ("Open", "blue"),
    "APPLIED_TO_DRAFT": ("Applied to Draft", "blue"),
    "CREDITED": ("Credited", "blue"),
    "PARTIALLY_APPLIED": ("Partially Applied", "blue"),
    "PAID": ("Paid", "green"),
    "SETTLED": ("Settled", "green"),
    "ACTIVE": ("Active", "green"),
    "POSTED": ("Posted", "green"),
    "FULL": ("Full Payment", "green"),
    "REFUNDED": ("Refunded", "green"),
    "FULLY_APPLIED": ("Fully Applied", "green"),
    "VOIDED": ("Voided", "red"),
    "REVERSED": ("Reversed", "red"),
    "CANCELLED": ("Cancelled", "red"),
    "OVERDUE": ("Overdue", "red"),
    "CLOSED": ("Closed", "grey"),
    "INACTIVE": ("Inactive", "grey"),
    "COW": ("Cow", "blue"),
    "BUFFALO": ("Buffalo", "green"),
}

_BADGE_STYLES: dict[str, tuple[str, str, str]] = {
    "amber": (TOKENS["amber_bg"], TOKENS["amber_fg"], TOKENS["amber_border"]),
    "blue": (TOKENS["blue_bg"], TOKENS["blue_fg"], TOKENS["blue_border"]),
    "green": (TOKENS["green_bg"], TOKENS["green_fg"], TOKENS["green_border"]),
    "red": (TOKENS["red_bg"], TOKENS["red_fg"], TOKENS["red_border"]),
    "grey": (TOKENS["grey_bg"], TOKENS["grey_fg"], TOKENS["grey_border"]),
    # Backward-compatible tone aliases
    "warning": (TOKENS["amber_bg"], TOKENS["amber_fg"], TOKENS["amber_border"]),
    "info": (TOKENS["blue_bg"], TOKENS["blue_fg"], TOKENS["blue_border"]),
    "success": (TOKENS["green_bg"], TOKENS["green_fg"], TOKENS["green_border"]),
    "danger": (TOKENS["red_bg"], TOKENS["red_fg"], TOKENS["red_border"]),
    "neutral": (TOKENS["grey_bg"], TOKENS["grey_fg"], TOKENS["grey_border"]),
}

DEFAULT_MILK_SVG = JUG_EMPTY_SVG


def _render_html(markup: str) -> None:
    """Render raw HTML via st.markdown with leading indentation stripped so Markdown never creates code blocks."""
    cleaned = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def format_inr(value: Decimal | float | int | str | None) -> str:
    """Format a numeric value in Indian rupee grouping (e.g., ₹1,18,457.00)."""
    if value is None:
        return "₹0.00"
    amt = Decimal(str(value)).quantize(Decimal("0.01"))
    sign = "-" if amt < 0 else ""
    amt = abs(amt)
    whole, frac = f"{amt:.2f}".split(".")
    if len(whole) <= 3:
        grouped = whole
    else:
        last3 = whole[-3:]
        rest = whole[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        grouped = ",".join(reversed(parts)) + "," + last3
    return f"{sign}₹{grouped}.{frac}"


def get_status_badge_spec(status: str | None) -> tuple[str, str]:
    """Return a normalized (label, semantic_tone) pair for a workflow status string."""
    raw = str(status or "").strip()
    if not raw:
        return ("Unknown", "grey")
    normalized = raw.upper().replace(" ", "_")
    if normalized in _STATUS_MAP:
        return _STATUS_MAP[normalized]
    return (raw.replace("_", " ").title(), "grey")


def page_header(
    title: str,
    subtitle: str | None = None,
    actions: Any = None,
) -> None:
    """Render a slim Linear/Stripe-style page header without a hero banner."""
    sub_html = (
        f'<p class="df-page-subtitle">{html.escape(subtitle)}</p>'
        if subtitle
        else ""
    )
    if actions is None:
        _render_html(
            f"""
            <div class="df-page-header">
                <div>
                    <h1 class="df-page-title">{html.escape(title)}</h1>
                    {sub_html}
                </div>
            </div>
            """
        )
    else:
        left, right = st.columns([3, 1])
        with left:
            _render_html(
                f'<h1 class="df-page-title">{html.escape(title)}</h1>{sub_html}'
            )
        with right:
            actions()
        st.divider()


def kpi_card(
    label: str,
    value: str,
    delta: str | None = None,
    hint: str | None = None,
    *,
    tone: str = "default",
    progress: float | None = None,
) -> None:
    """Render an asymmetric KPI card with tabular numbers, optional delta & progress."""
    tone_cls = ""
    if tone in {"amber", "blue"}:
        tone_cls = f" df-kpi-card--{tone}"
    delta_html = (
        f'<div class="df-kpi-delta">{html.escape(delta)}</div>' if delta else ""
    )
    hint_html = f'<div class="df-kpi-hint">{html.escape(hint)}</div>' if hint else ""
    progress_html = ""
    if progress is not None:
        pct = max(0.0, min(100.0, float(progress) * 100.0))
        progress_html = (
            f'<div class="df-progress-track">'
            f'<div class="df-progress-fill" style="width:{pct:.1f}%;"></div>'
            f"</div>"
        )

    _render_html(
        f"""
        <div class="df-kpi-card{tone_cls}">
            <div class="df-kpi-label">{html.escape(label)}</div>
            <div class="df-kpi-value">{html.escape(value)}</div>
            {delta_html}
            {progress_html}
            {hint_html}
        </div>
        """
    )


def section(title: str, action: Any = None, *, subtitle: str | None = None) -> None:
    """Render a section heading with an optional right-side action callback."""
    sub_html = (
        f'<p class="df-section-sub">{html.escape(subtitle)}</p>' if subtitle else ""
    )
    if action is None:
        _render_html(
            f"""
            <div class="df-section-header">
                <div>
                    <h3 class="df-section-title">{html.escape(title)}</h3>
                    {sub_html}
                </div>
            </div>
            """
        )
    else:
        left, right = st.columns([4, 1])
        with left:
            _render_html(
                f'<h3 class="df-section-title">{html.escape(title)}</h3>{sub_html}'
            )
        with right:
            action()


def status_badge(status: str | None, *, label: str | None = None) -> str:
    """Render a semantic pill badge and return its HTML string."""
    auto_label, tone = get_status_badge_spec(status)
    text = label or auto_label
    bg, fg, border = _BADGE_STYLES.get(tone, _BADGE_STYLES["grey"])
    badge_html = (
        f'<span class="df-badge" style="background:{bg};color:{fg};'
        f'border-color:{border};">{html.escape(text)}</span>'
    )
    st.markdown(badge_html, unsafe_allow_html=True)
    return badge_html


def empty_state(
    icon: str | None,
    title: str,
    hint: str,
    cta: Any = None,
) -> None:
    """Render a clean bordered empty-state panel with SVG mark and optional CTA."""
    svg = icon or DEFAULT_MILK_SVG
    _render_html(
        f"""
        <div class="df-empty-state">
            <div class="df-empty-icon">{svg}</div>
            <div class="df-empty-title">{html.escape(title)}</div>
            <div class="df-empty-text">{html.escape(hint)}</div>
        </div>
        """
    )
    if callable(cta):
        cta()


def data_table(
    df: pd.DataFrame,
    formats: Mapping[str, Any] | None = None,
    *,
    height: int | None = None,
) -> None:
    """Render a styled Streamlit dataframe with right-aligned numeric columns."""
    if df.empty:
        return
    column_config: dict[str, Any] = {}
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            fmt = formats.get(col) if formats and col in formats else None
            column_config[col] = st.column_config.NumberColumn(
                label=str(col),
                format=fmt,
            )
    kwargs: dict[str, Any] = {
        "width": "stretch",
        "hide_index": True,
        "column_config": column_config,
    }
    if height is not None:
        kwargs["height"] = height
    st.dataframe(df, **kwargs)


def inline_alert(
    message: str,
    *,
    kind: str = "info",
    title: str | None = None,
) -> None:
    """Render a semantic inline alert banner."""
    tone_map = {
        "info": "blue",
        "warning": "amber",
        "error": "red",
        "danger": "red",
        "success": "green",
    }
    tone = tone_map.get(kind, "blue")
    bg, fg, border = _BADGE_STYLES[tone]
    title_html = (
        f'<div class="df-alert-title">{html.escape(title)}</div>' if title else ""
    )
    _render_html(
        f"""
        <div class="df-alert" style="background:{bg};color:{fg};border-color:{border};">
            {title_html}
            <div>{html.escape(message)}</div>
        </div>
        """
    )


# ---------------------------------------------------------------------------
# Backward-compatible helpers preserved for existing pages & unit tests
# ---------------------------------------------------------------------------


def inject_base_styles() -> None:
    """Apply default app theme styles."""
    inject_theme(public=False)


def render_page_header(
    title: str,
    subtitle: str | None = None,
    *,
    eyebrow: str | None = None,
    badge_text: str | None = None,
    badge_tone: str = "blue",
) -> None:
    """Backward-compatible wrapper around slim page_header."""
    del eyebrow, badge_text, badge_tone
    page_header(title, subtitle)


def render_section_header(title: str, subtitle: str | None = None) -> None:
    """Backward-compatible wrapper around section()."""
    section(title, subtitle=subtitle)


def render_kpi_card(
    label: str,
    value: str,
    meta: str | None = None,
    *,
    tone: str = "default",
) -> None:
    """Backward-compatible wrapper around kpi_card."""
    mapped_tone = "amber" if tone == "warning" else ("blue" if tone == "accent" else "default")
    kpi_card(label, value, hint=meta, tone=mapped_tone)


def render_kpi_grid(
    items: list[tuple[Any, ...]],
    *,
    columns: int = 4,
) -> None:
    """Render a responsive multi-row grid of KPI cards."""
    if not items:
        return
    cols_per_row = max(1, columns)
    for start in range(0, len(items), cols_per_row):
        row_items = items[start : start + cols_per_row]
        cols = st.columns(len(row_items))
        for col, entry in zip(cols, row_items):
            label = str(entry[0])
            value = str(entry[1])
            meta = str(entry[2]) if len(entry) > 2 and entry[2] is not None else None
            tone = str(entry[3]) if len(entry) > 3 and entry[3] is not None else "default"
            with col:
                render_kpi_card(label, value, meta, tone=tone)


def render_status_badge(status: str | None, *, label: str | None = None) -> None:
    """Backward-compatible wrapper around status_badge."""
    status_badge(status, label=label)


def render_empty_state(title: str, message: str) -> None:
    """Backward-compatible wrapper around empty_state."""
    empty_state(DEFAULT_MILK_SVG, title, message)


def render_detail_card(
    title: str,
    rows: list[tuple[str, str]],
    *,
    footer: str | None = None,
) -> None:
    """Render a structured key-value summary card."""
    items_html = "".join(
        f'<div><div class="df-detail-item-label">{html.escape(k)}</div>'
        f'<div class="df-detail-item-val">{html.escape(v)}</div></div>'
        for k, v in rows
    )
    footer_html = (
        f'<div class="df-detail-footer">{html.escape(footer)}</div>'
        if footer
        else ""
    )
    _render_html(
        f"""
        <div class="df-detail-card">
            <div class="df-detail-title">{html.escape(title)}</div>
            <div class="df-detail-grid">{items_html}</div>
            {footer_html}
        </div>
        """
    )


def render_confirmation_banner(
    title: str,
    message: str,
    *,
    tone: str = "warning",
) -> None:
    """Render a contextual callout before actions."""
    kind = "error" if tone in ("danger", "red", "error") else (
        "info" if tone in ("info", "blue") else "warning"
    )
    inline_alert(message, kind=kind, title=title)


def style_chart_figure(fig: Any) -> Any:
    """Harmonize Matplotlib figures with the DairyFlow palette."""
    if fig is None:
        return None
    fig.patch.set_facecolor(TOKENS["surface"])
    for ax in fig.get_axes():
        ax.set_facecolor(TOKENS["surface"])
        ax.grid(True, axis="y", linestyle="--", linewidth=0.65, color=TOKENS["border"], alpha=0.9)
        ax.set_axisbelow(True)
        for spine_name in ("top", "right"):
            if spine_name in ax.spines:
                ax.spines[spine_name].set_visible(False)
        for spine_name in ("bottom", "left"):
            if spine_name in ax.spines:
                ax.spines[spine_name].set_color(TOKENS["border"])
                ax.spines[spine_name].set_linewidth(0.95)
        ax.title.set_color(TOKENS["ink"])
        ax.title.set_fontweight("bold")
        ax.title.set_fontsize(11)
        ax.xaxis.label.set_color(TOKENS["muted"])
        ax.yaxis.label.set_color(TOKENS["muted"])
        ax.xaxis.label.set_fontsize(9)
        ax.yaxis.label.set_fontsize(9)
        ax.tick_params(colors=TOKENS["muted"], labelsize=8.5)
        legend = ax.get_legend()
        if legend is not None:
            frame = legend.get_frame()
            frame.set_facecolor(TOKENS["bg"])
            frame.set_edgecolor(TOKENS["border"])
            for text in legend.get_texts():
                text.set_color(TOKENS["ink"])
                text.set_fontsize(8.5)
    try:
        fig.tight_layout()
    except Exception:
        pass
    return fig


def show_success(message: str) -> None:
    """Display a standardized success banner."""
    st.success(message, icon="✅")


def show_error(message: str) -> None:
    """Display a standardized error banner."""
    st.error(message, icon="⚠️")


def show_info(message: str) -> None:
    """Display a standardized informational banner."""
    st.info(message, icon="ℹ️")


def render_feedback(
    result: ServiceResult | None = None,
    *,
    success_message: str | None = None,
) -> bool:
    """Render standardized success/error feedback from a ServiceResult."""
    if result is None:
        return False
    if result.ok:
        clear_dashboard_cache()
        show_success(success_message or "Operation completed successfully.")
        return True

    detail = result.error or "An unexpected database error occurred."
    if result.pgcode:
        show_error(f"{detail} (Code: {result.pgcode})")
    else:
        show_error(detail)
    return False


def render_metric_placeholders(
    items: list[tuple[str, str, str]],
) -> None:
    """Render a clean row of metric cards."""
    cols = st.columns(len(items))
    for col, (label, value, help_note) in zip(cols, items):
        with col:
            st.metric(label=label, value=value, delta=help_note, delta_color="off")


def render_db_status_badge() -> ConnectionCheckResult:
    """Check PostgreSQL connectivity and display a credential-safe status indicator."""
    status = verify_connection()
    if status.ok:
        db_name = html.escape(str(status.database or "unknown"))
        tz_name = html.escape(str(status.timezone or "UTC"))
        st.sidebar.markdown(
            f'<div class="df-sidebar-user"><div class="df-sidebar-user-name">'
            f'DB: {db_name}</div><div class="df-sidebar-user-role">TZ: {tz_name}</div></div>',
            unsafe_allow_html=True,
        )
    else:
        err = html.escape(str(status.error or "Check .env configuration."))
        st.sidebar.markdown(
            f'<div class="df-sidebar-user"><div class="df-sidebar-user-name">'
            f'DB Unavailable</div><div class="df-sidebar-user-role">{err}</div></div>',
            unsafe_allow_html=True,
        )
    return status
