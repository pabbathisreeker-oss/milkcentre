"""Read-only Centre Performance Report data assembler and ReportLab PDF builder."""

from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from services.analytics.charts import (
    plot_daily_collection_trend,
    plot_quality_trends,
    plot_top_farmers,
)
from services.analytics.metrics import (
    analyze_fat_snf_quality,
    analyze_quality_trends,
    compare_milk_types,
    filter_by_date_range,
    rank_farmer_performance,
    summarize_daily_collections,
)
from services.analytics.queries import validate_date_range

_IST = ZoneInfo("Asia/Kolkata")
_BLUE = colors.HexColor("#1457A8")
_SKY = colors.HexColor("#EAF1FB")
_MINT = colors.HexColor("#E0F4EF")
_INK = colors.HexColor("#12263F")
_MUTED = colors.HexColor("#5B6B80")
_BORDER = colors.HexColor("#DCE4EE")
_AMBER_BG = colors.HexColor("#FEF5E4")


def _configure_pdf_fonts() -> tuple[str, str, str, str]:
    """Register Unicode TTF fonts supporting ₹ when available; fall back to Helvetica."""
    candidates = [
        (
            "SegoeUI",
            Path("C:/Windows/Fonts/segoeui.ttf"),
            Path("C:/Windows/Fonts/segoeuib.ttf"),
            Path("C:/Windows/Fonts/segoeuii.ttf"),
            Path("C:/Windows/Fonts/segoeuiz.ttf"),
        ),
        (
            "DejaVuSans",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf"),
        ),
    ]
    for family, regular, bold, italic, bold_italic in candidates:
        if regular.is_file() and bold.is_file():
            try:
                if family not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(family, str(regular)))
                    pdfmetrics.registerFont(TTFont(f"{family}-Bold", str(bold)))
                    pdfmetrics.registerFont(
                        TTFont(f"{family}-Italic", str(italic if italic.is_file() else regular))
                    )
                    pdfmetrics.registerFont(
                        TTFont(f"{family}-BoldItalic", str(bold_italic if bold_italic.is_file() else bold))
                    )
                    pdfmetrics.registerFontFamily(
                        family,
                        normal=family,
                        bold=f"{family}-Bold",
                        italic=f"{family}-Italic",
                        boldItalic=f"{family}-BoldItalic",
                    )
                return family, f"{family}-Bold", f"{family}-Italic", "₹"
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Rs. "


_PDF_FONT, _PDF_FONT_BOLD, _PDF_FONT_ITALIC, _RUPEE_PREFIX = _configure_pdf_fonts()


def _fmt_rs(value: float | Decimal | int | None) -> str:
    """Format currency with Indian digit grouping and ₹ (or Rs. fallback)."""
    if value is None:
        return "Unavailable"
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
    return f"{sign}{_RUPEE_PREFIX}{grouped}.{frac}"


def _fmt_litres(value: float | None) -> str:
    if value is None:
        return "Unavailable"
    return f"{value:,.2f} L"


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "Unavailable (no data)"
    return f"{value:.2f}%"


def _overlaps(start_a: date | None, end_a: date | None, start_b: date, end_b: date) -> bool:
    if start_a is None or end_a is None:
        return False
    return start_a <= end_b and end_a >= start_b


def build_centre_performance_data(
    *,
    from_date: date,
    to_date: date,
    collections_df: pd.DataFrame,
    farmers: list[dict[str, Any]],
    statements_df: pd.DataFrame,
    advances_df: pd.DataFrame,
    cycles: list[dict[str, Any]],
    refunds: list[dict[str, Any]],
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Assemble all 8 sections of the Centre Performance Report strictly from real data."""
    validate_date_range(from_date, to_date)
    gen_ts = generated_at or datetime.now(_IST)
    calendar_days = (to_date - from_date).days + 1

    # 1. Centre Overview
    total_farmers = len(farmers)
    active_farmers = sum(1 for f in farmers if f.get("is_active"))
    inactive_farmers = total_farmers - active_farmers
    villages = sorted({str(f["village"]).strip() for f in farmers if f.get("village")})

    overview = {
        "from_date": from_date,
        "to_date": to_date,
        "calendar_days": calendar_days,
        "generated_at": gen_ts.strftime("%Y-%m-%d %H:%M IST"),
        "total_farmers": total_farmers,
        "active_farmers": active_farmers,
        "inactive_farmers": inactive_farmers,
        "villages_count": len(villages),
        "villages": villages,
    }

    # Filter collections strictly to [from_date, to_date]
    period_colls = filter_by_date_range(
        collections_df,
        date_col="collection_date",
        start_date=from_date,
        end_date=to_date,
    )
    daily_df = summarize_daily_collections(period_colls)
    milk_type_df = compare_milk_types(period_colls)

    cow_litres = 0.0
    buffalo_litres = 0.0
    if not milk_type_df.empty:
        for _, row in milk_type_df.iterrows():
            if row["milk_type"] == "COW":
                cow_litres = float(row["total_litres"])
            elif row["milk_type"] == "BUFFALO":
                buffalo_litres = float(row["total_litres"])

    morning_litres = 0.0
    morning_count = 0
    evening_litres = 0.0
    evening_count = 0
    if not period_colls.empty and "shift" in period_colls.columns:
        m_df = period_colls[period_colls["shift"] == "MORNING"]
        e_df = period_colls[period_colls["shift"] == "EVENING"]
        morning_count = int(len(m_df))
        morning_litres = round(float(m_df["quantity_litres"].fillna(0).sum()), 2)
        evening_count = int(len(e_df))
        evening_litres = round(float(e_df["quantity_litres"].fillna(0).sum()), 2)

    total_litres = round(
        float(period_colls["quantity_litres"].fillna(0).sum()) if not period_colls.empty else 0.0,
        2,
    )
    period_collection_value = round(
        float(period_colls["total_amount"].fillna(0).sum()) if not period_colls.empty else 0.0,
        2,
    )
    active_collection_days = int(len(daily_df))
    avg_per_collection_day = (
        round(total_litres / active_collection_days, 2)
        if active_collection_days > 0
        else None
    )
    avg_per_calendar_day = round(total_litres / calendar_days, 2)

    collections_sec = {
        "delivery_count": int(len(period_colls)),
        "total_litres": total_litres,
        "cow_litres": round(cow_litres, 2),
        "buffalo_litres": round(buffalo_litres, 2),
        "morning_litres": morning_litres,
        "morning_count": morning_count,
        "evening_litres": evening_litres,
        "evening_count": evening_count,
        "active_collection_days": active_collection_days,
        "avg_per_collection_day": avg_per_collection_day,
        "avg_per_calendar_day": avg_per_calendar_day,
        "daily_summary_df": daily_df,
        "milk_type_df": milk_type_df,
        "filtered_collections_df": period_colls,
    }

    # 3. Milk Quality Analysis
    quality_stats = analyze_fat_snf_quality(period_colls)
    quality_trends_df = analyze_quality_trends(period_colls, freq="D")
    quality_sec = {
        "sample_count": quality_stats["sample_count"],
        "weighted_avg_fat": quality_stats["overall"]["weighted_avg_fat"],
        "weighted_avg_snf": quality_stats["overall"]["weighted_avg_snf"],
        "by_milk_type": quality_stats["by_milk_type"],
        "quality_trends_df": quality_trends_df,
    }

    # 4. Farmer Performance
    ranked_df = rank_farmer_performance(period_colls, metric="total_litres")
    supplying_count = (
        int(period_colls["farmer_id"].nunique()) if not period_colls.empty else 0
    )
    farmers_perf_sec = {
        "supplying_farmers_count": supplying_count,
        "ranked_df": ranked_df,
        "top_suppliers_df": ranked_df.head(10).reset_index(drop=True),
    }

    # 5 & 7. Statements & Cycles overlapping [from_date, to_date]
    overlapping_cycles = [
        c
        for c in cycles
        if _overlaps(c.get("start_date"), c.get("end_date"), from_date, to_date)
    ]
    if not statements_df.empty and "start_date" in statements_df.columns and "end_date" in statements_df.columns:
        s_dates = pd.to_datetime(statements_df["start_date"]).dt.date
        e_dates = pd.to_datetime(statements_df["end_date"]).dt.date
        mask = (s_dates <= to_date) & (e_dates >= from_date)
        period_stmts = statements_df[mask].copy()
    else:
        period_stmts = statements_df.iloc[0:0].copy() if not statements_df.empty else pd.DataFrame()

    if period_stmts.empty:
        financials_sec = {
            "period_collection_value": period_collection_value,
            "overlapping_statement_count": 0,
            "statement_gross_milk": 0.0,
            "total_deductions": 0.0,
            "advance_refund_credits": 0.0,
            "net_payable": 0.0,
            "amount_paid": 0.0,
            "pending_payments": 0.0,
        }
        stmt_status_counts: dict[str, int] = {}
    else:
        financials_sec = {
            "period_collection_value": period_collection_value,
            "overlapping_statement_count": int(len(period_stmts)),
            "statement_gross_milk": round(float(period_stmts["gross_milk_amount"].fillna(0).sum()), 2),
            "total_deductions": round(float(period_stmts["total_deductions"].fillna(0).sum()), 2),
            "advance_refund_credits": round(float(period_stmts["advance_refund_credits"].fillna(0).sum()), 2),
            "net_payable": round(float(period_stmts["net_payable_amount"].fillna(0).sum()), 2),
            "amount_paid": round(float(period_stmts["total_paid"].fillna(0).sum()), 2),
            "pending_payments": round(float(period_stmts["remaining_payable"].fillna(0).sum()), 2),
        }
        stmt_status_counts = {
            str(k): int(v)
            for k, v in period_stmts["payment_status"].value_counts().items()
        }

    cycles_sec = {
        "total_cycles": len(overlapping_cycles),
        "open_cycles": sum(1 for c in overlapping_cycles if c.get("status") == "OPEN"),
        "closed_cycles": sum(1 for c in overlapping_cycles if c.get("status") == "CLOSED"),
        "paid_cycles": sum(1 for c in overlapping_cycles if c.get("status") == "PAID"),
        "cycles_list": overlapping_cycles,
        "statements_generated": int(len(period_stmts)),
        "paid_statements": stmt_status_counts.get("PAID", 0),
        "partially_paid_statements": stmt_status_counts.get("PARTIALLY_PAID", 0),
        "pending_statements": stmt_status_counts.get("FINALIZED", 0) + stmt_status_counts.get("DRAFT", 0),
        "draft_statements": stmt_status_counts.get("DRAFT", 0),
        "finalized_unpaid_statements": stmt_status_counts.get("FINALIZED", 0),
    }

    # 6. Advances and Refunds
    if advances_df.empty:
        adv_sec = {
            "issued_in_period_count": 0,
            "issued_in_period_amount": 0.0,
            "total_advances": 0,
            "cancelled_count": 0,
            "cancelled_amount": 0.0,
            "effective_principal": 0.0,
            "recovered_amount": 0.0,
            "outstanding_amount": 0.0,
        }
    else:
        adv_dates = pd.to_datetime(advances_df["advance_date"]).dt.date
        adv_in_period = advances_df[(adv_dates >= from_date) & (adv_dates <= to_date)]
        non_cancelled_period = adv_in_period[adv_in_period["advance_status"] != "CANCELLED"]
        cancelled_all = advances_df[advances_df["advance_status"] == "CANCELLED"]
        active_all = advances_df[advances_df["advance_status"] != "CANCELLED"]
        adv_sec = {
            "issued_in_period_count": int(len(non_cancelled_period)),
            "issued_in_period_amount": round(float(non_cancelled_period["principal_amount"].fillna(0).sum()), 2),
            "total_advances": int(len(active_all)),
            "cancelled_count": int(len(cancelled_all)),
            "cancelled_amount": round(float(cancelled_all["principal_amount"].fillna(0).sum()), 2),
            "effective_principal": round(float(active_all["effective_principal"].fillna(0).sum()), 2),
            "recovered_amount": round(float(active_all["finalized_deductions"].fillna(0).sum()), 2),
            "outstanding_amount": round(float(active_all["outstanding_amount"].fillna(0).sum()), 2),
        }

    pending_ref = [r for r in refunds if r.get("refund_state") == "PENDING_REFUND"]
    credited_ref = [r for r in refunds if r.get("refund_state") in ("APPLIED_TO_DRAFT", "CREDITED")]
    paid_ref = [r for r in refunds if r.get("refund_state") == "REFUNDED"]
    adv_sec.update(
        {
            "refund_count": len(refunds),
            "pending_refund_count": len(pending_ref),
            "pending_refund_amount": round(sum(float(r.get("excess_recovered_amount") or 0) for r in pending_ref), 2),
            "credited_refund_count": len(credited_ref),
            "credited_refund_amount": round(sum(float(r.get("excess_recovered_amount") or 0) for r in credited_ref), 2),
            "refunded_count": len(paid_ref),
            "refunded_amount": round(sum(float(r.get("excess_recovered_amount") or 0) for r in paid_ref), 2),
        }
    )

    # 8. Final Centre Summary (strictly data-derived observations)
    observations: list[str] = []
    if collections_sec["delivery_count"] == 0:
        observations.append(
            f"No non-voided milk deliveries were recorded between {from_date.isoformat()} and {to_date.isoformat()}."
        )
    else:
        cow_pct = round((cow_litres / total_litres) * 100.0, 1) if total_litres > 0 else 0.0
        buf_pct = round((buffalo_litres / total_litres) * 100.0, 1) if total_litres > 0 else 0.0
        observations.append(
            f"Recorded {collections_sec['delivery_count']} deliveries totaling {total_litres:,.2f} L across "
            f"{supplying_count} supplying farmer(s) ({cow_pct}% Cow, {buf_pct}% Buffalo)."
        )
        observations.append(
            f"Average collection was {avg_per_collection_day:,.2f} L per active collection day "
            f"({active_collection_days} active day(s) out of {calendar_days} calendar day(s))."
        )
        observations.append(
            f"Quantity-weighted milk quality averaged {quality_sec['weighted_avg_fat']:.2f}% FAT "
            f"and {quality_sec['weighted_avg_snf']:.2f}% SNF."
        )

    if financials_sec["overlapping_statement_count"] == 0:
        observations.append(
            "No payment statements belong to cycles overlapping this reporting period."
        )
    else:
        observations.append(
            f"Overlapping cycle statements ({financials_sec['overlapping_statement_count']}) total "
            f"{_fmt_rs(financials_sec['net_payable'])} net payable, with "
            f"{_fmt_rs(financials_sec['amount_paid'])} paid and {_fmt_rs(financials_sec['pending_payments'])} pending."
        )

    if adv_sec["outstanding_amount"] > 0 or adv_sec["pending_refund_count"] > 0:
        observations.append(
            f"Current centre-wide outstanding advances stand at {_fmt_rs(adv_sec['outstanding_amount'])}; "
            f"pending excess-recovery refunds: {adv_sec['pending_refund_count']} "
            f"({_fmt_rs(adv_sec['pending_refund_amount'])})."
        )

    return {
        "overview": overview,
        "collections": collections_sec,
        "quality": quality_sec,
        "farmers_perf": farmers_perf_sec,
        "financials": financials_sec,
        "advances_refunds": adv_sec,
        "cycles_summary": cycles_sec,
        "final_summary": {"observations": observations},
    }


class _NumberedCanvas(canvas.Canvas):
    """Canvas adding DairyFlow header (pages 2+) and 'Page X of Y' footer."""

    def __init__(self, *args: Any, period_label: str = "", generated_label: str = "", **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._period_label = period_label
        self._generated_label = generated_label

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(num_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, page_count: int) -> None:
        width, height = A4
        page_num = self._pageNumber
        self.saveState()
        if page_num > 1:
            self.setStrokeColor(_BORDER)
            self.setLineWidth(0.6)
            self.line(16 * mm, height - 14 * mm, width - 16 * mm, height - 14 * mm)
            self.setFont(_PDF_FONT_BOLD, 8.5)
            self.setFillColor(_BLUE)
            self.drawString(16 * mm, height - 11.5 * mm, "DairyFlow · Centre Performance Report")
            self.setFont(_PDF_FONT, 8.5)
            self.setFillColor(_MUTED)
            self.drawRightString(width - 16 * mm, height - 11.5 * mm, self._period_label)

        self.setStrokeColor(_BORDER)
        self.setLineWidth(0.6)
        self.line(16 * mm, 13 * mm, width - 16 * mm, 13 * mm)
        self.setFont(_PDF_FONT, 8)
        self.setFillColor(_MUTED)
        self.drawString(16 * mm, 8.5 * mm, f"Generated: {self._generated_label}")
        self.drawRightString(width - 16 * mm, 8.5 * mm, f"Page {page_num} of {page_count}")
        self.restoreState()


def _fig_to_rl_image(fig: Any, width_mm: float = 172.0) -> RLImage:
    """Render a Matplotlib figure to a PNG buffer and close it immediately."""
    try:
        fig.patch.set_facecolor("#FFFFFF")
        for ax in fig.get_axes():
            ax.set_facecolor("#FFFFFF")
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        buf.seek(0)
        w, h = fig.get_size_inches()
        aspect = h / w if w > 0 else 0.45
        return RLImage(buf, width=width_mm * mm, height=(width_mm * aspect) * mm)
    finally:
        plt.close(fig)


def _styled_table(data: list[list[Any]], col_widths: list[float], *, right_align_cols: set[int] | None = None) -> Table:
    tbl = Table(data, colWidths=[w * mm for w in col_widths], repeatRows=1)
    cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), _BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), _PDF_FONT_BOLD),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("FONTNAME", (0, 1), (-1, -1), _PDF_FONT),
        ("FONTSIZE", (0, 1), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 1), (-1, -1), _INK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SKY]),
        ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    if right_align_cols:
        for idx in right_align_cols:
            cmds.append(("ALIGN", (idx, 1), (idx, -1), "RIGHT"))
            cmds.append(("ALIGN", (idx, 0), (idx, 0), "RIGHT"))
    tbl.setStyle(TableStyle(cmds))
    return tbl


def render_centre_performance_pdf(report: dict[str, Any]) -> bytes:
    """Render the 8-section Centre Performance Report into PDF bytes."""
    ov = report["overview"]
    co = report["collections"]
    qu = report["quality"]
    fp = report["farmers_perf"]
    fi = report["financials"]
    ad = report["advances_refunds"]
    cy = report["cycles_summary"]
    su = report["final_summary"]

    period_label = f"Period: {ov['from_date'].isoformat()} to {ov['to_date'].isoformat()}"
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="DairyFlow Centre Performance Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DFTitle", parent=styles["Title"], fontName=_PDF_FONT_BOLD, fontSize=18, textColor=_BLUE, alignment=0, spaceAfter=4
    )
    sub_style = ParagraphStyle(
        "DFSub", parent=styles["Normal"], fontName=_PDF_FONT, fontSize=9.5, textColor=_MUTED, spaceAfter=10
    )
    h2_style = ParagraphStyle(
        "DFH2", parent=styles["Heading2"], fontName=_PDF_FONT_BOLD, fontSize=12, textColor=_BLUE, spaceBefore=12, spaceAfter=6
    )
    body_style = ParagraphStyle(
        "DFBody", parent=styles["Normal"], fontName=_PDF_FONT, fontSize=9, leading=13, textColor=_INK, spaceAfter=4
    )
    note_style = ParagraphStyle(
        "DFNote", parent=styles["Normal"], fontName=_PDF_FONT_ITALIC, fontSize=8.5, textColor=_MUTED, spaceAfter=6
    )

    story: list[Any] = []
    story.append(Paragraph("DairyFlow · Centre Performance Report", title_style))
    story.append(Paragraph(f"{period_label} &nbsp;|&nbsp; Generated: {ov['generated_at']}", sub_style))

    # 1. Centre Overview
    ov_block: list[Any] = [
        Paragraph("1. Centre Overview", h2_style),
        _styled_table(
            [
                ["Metric", "Value", "Metric", "Value"],
                ["Report Period", f"{ov['from_date']} to {ov['to_date']}", "Calendar Days", str(ov["calendar_days"])],
                ["Total Farmers", str(ov["total_farmers"]), "Active / Inactive", f"{ov['active_farmers']} / {ov['inactive_farmers']}"],
                ["Villages Covered", str(ov["villages_count"]), "Generated At", ov["generated_at"]],
            ],
            [40, 48, 40, 50],
        ),
    ]
    if ov["villages"]:
        ov_block.append(Spacer(1, 3 * mm))
        ov_block.append(Paragraph(f"Villages: {', '.join(ov['villages'])}", note_style))
    story.append(KeepTogether(ov_block))

    # 2. Milk Collection Summary
    story.append(
        KeepTogether(
            [
                Paragraph("2. Milk Collection Summary", h2_style),
                _styled_table(
                    [
                        ["Metric", "Value", "Metric", "Value"],
                        ["Total Litres Collected", _fmt_litres(co["total_litres"]), "Total Deliveries", str(co["delivery_count"])],
                        ["Cow Milk", _fmt_litres(co["cow_litres"]), "Buffalo Milk", _fmt_litres(co["buffalo_litres"])],
                        ["Morning Shift", f"{_fmt_litres(co['morning_litres'])} ({co['morning_count']})", "Evening Shift", f"{_fmt_litres(co['evening_litres'])} ({co['evening_count']})"],
                        ["Avg / Active Day", _fmt_litres(co["avg_per_collection_day"]), "Avg / Calendar Day", _fmt_litres(co["avg_per_calendar_day"])],
                    ],
                    [42, 46, 42, 48],
                ),
            ]
        )
    )
    if co["delivery_count"] > 0:
        story.append(Spacer(1, 4 * mm))
        story.append(_fig_to_rl_image(plot_daily_collection_trend(co["daily_summary_df"]), width_mm=174))
    else:
        story.append(Paragraph("No non-voided milk deliveries in this date range — daily trend chart omitted.", note_style))

    # 3. Milk Quality Analysis
    fat_mins = [v["min_fat"] for v in qu["by_milk_type"].values() if v.get("min_fat") is not None]
    fat_maxs = [v["max_fat"] for v in qu["by_milk_type"].values() if v.get("max_fat") is not None]
    snf_mins = [v["min_snf"] for v in qu["by_milk_type"].values() if v.get("min_snf") is not None]
    snf_maxs = [v["max_snf"] for v in qu["by_milk_type"].values() if v.get("max_snf") is not None]
    overall_fat_range = f"{min(fat_mins)}–{max(fat_maxs)}%" if (qu["sample_count"] and fat_mins and fat_maxs) else "Unavailable"
    overall_snf_range = f"{min(snf_mins)}–{max(snf_maxs)}%" if (qu["sample_count"] and snf_mins and snf_maxs) else "Unavailable"

    q_rows = [
        ["Milk Type", "Weighted FAT (%)", "Weighted SNF (%)", "FAT Range", "SNF Range"],
        [
            "Overall",
            _fmt_pct(qu["weighted_avg_fat"]),
            _fmt_pct(qu["weighted_avg_snf"]),
            overall_fat_range,
            overall_snf_range,
        ],
    ]
    for mtype, stats in qu["by_milk_type"].items():
        q_rows.append(
            [
                mtype,
                _fmt_pct(stats["weighted_avg_fat"]),
                _fmt_pct(stats["weighted_avg_snf"]),
                f"{stats['min_fat']}–{stats['max_fat']}%" if stats["min_fat"] is not None else "Unavailable",
                f"{stats['min_snf']}–{stats['max_snf']}%" if stats["min_snf"] is not None else "Unavailable",
            ]
        )
    story.append(
        KeepTogether(
            [
                Paragraph("3. Milk Quality Analysis (Quantity-Weighted)", h2_style),
                _styled_table(q_rows, [32, 38, 38, 35, 35], right_align_cols={1, 2, 3, 4}),
            ]
        )
    )
    if qu["sample_count"] > 0 and not qu["quality_trends_df"].empty:
        story.append(Spacer(1, 4 * mm))
        story.append(_fig_to_rl_image(plot_quality_trends(qu["quality_trends_df"]), width_mm=174))

    # 4. Farmer Performance
    story.append(Paragraph("4. Farmer Performance", h2_style))
    story.append(
        Paragraph(
            f"Supplying farmers in period: <b>{fp['supplying_farmers_count']}</b> of {ov['active_farmers']} active farmers.",
            body_style,
        )
    )
    if not fp["top_suppliers_df"].empty:
        top_rows = [["Rank", "Code", "Farmer", "Village", "Deliveries", "Litres", "Amount"]]
        for _, r in fp["top_suppliers_df"].iterrows():
            top_rows.append(
                [
                    str(int(r["rank"])),
                    str(r["farmer_code"]),
                    str(r["full_name"])[:24],
                    str(r["village"])[:16],
                    str(int(r["delivery_count"])),
                    f"{float(r['total_litres']):,.2f}",
                    _fmt_rs(r["total_amount"]),
                ]
            )
        story.append(_styled_table(top_rows, [14, 22, 44, 30, 20, 22, 26], right_align_cols={0, 4, 5, 6}))
        story.append(Spacer(1, 4 * mm))
        story.append(_fig_to_rl_image(plot_top_farmers(fp["ranked_df"], top_n=8), width_mm=174))
    else:
        story.append(Paragraph("No farmer deliveries recorded during this period.", note_style))

    # 5. Financial Summary
    story.append(
        KeepTogether(
            [
                Paragraph("5. Financial Summary", h2_style),
                Paragraph(
                    "Collection value reflects deliveries dated inside the period; statement figures reflect payment cycles overlapping the period.",
                    note_style,
                ),
                _styled_table(
                    [
                        ["Financial Item", "Amount"],
                        ["Gross Milk Value (Collections in Period)", _fmt_rs(fi["period_collection_value"])],
                        ["Gross Milk Amount (Overlapping Statements)", _fmt_rs(fi["statement_gross_milk"])],
                        ["Advance Deductions Applied", _fmt_rs(fi["total_deductions"])],
                        ["Advance Refund Credits Applied", _fmt_rs(fi["advance_refund_credits"])],
                        ["Net Payable (Overlapping Statements)", _fmt_rs(fi["net_payable"])],
                        ["Amount Paid", _fmt_rs(fi["amount_paid"])],
                        ["Pending Payments", _fmt_rs(fi["pending_payments"])],
                    ],
                    [115, 63],
                    right_align_cols={1},
                ),
            ]
        )
    )

    # 6. Advances and Refunds
    story.append(
        KeepTogether(
            [
                Paragraph("6. Advances and Refunds", h2_style),
                _styled_table(
                    [
                        ["Advances & Refunds Metric", "Count", "Amount"],
                        ["Advances Issued in Period", str(ad["issued_in_period_count"]), _fmt_rs(ad["issued_in_period_amount"])],
                        ["Active/Settled Advances (Centre Total)", str(ad["total_advances"]), _fmt_rs(ad["effective_principal"])],
                        ["Recovered via Finalized Deductions", "—", _fmt_rs(ad["recovered_amount"])],
                        ["Current Outstanding Advances", "—", _fmt_rs(ad["outstanding_amount"])],
                        ["Cancelled Advances", str(ad["cancelled_count"]), _fmt_rs(ad["cancelled_amount"])],
                        ["Pending Excess-Recovery Refunds", str(ad["pending_refund_count"]), _fmt_rs(ad["pending_refund_amount"])],
                        ["Credited / Refunded Adjustments", str(ad["credited_refund_count"] + ad["refunded_count"]), _fmt_rs(ad["credited_refund_amount"] + ad["refunded_amount"])],
                    ],
                    [102, 26, 50],
                    right_align_cols={1, 2},
                ),
            ]
        )
    )

    # 7. Payment Cycle Summary
    story.append(
        KeepTogether(
            [
                Paragraph("7. Payment Cycle Summary (Overlapping Period)", h2_style),
                _styled_table(
                    [
                        ["Cycle / Statement Metric", "Count", "Cycle / Statement Metric", "Count"],
                        ["Overlapping Cycles", str(cy["total_cycles"]), "Statements Generated", str(cy["statements_generated"])],
                        ["Open Cycles", str(cy["open_cycles"]), "Paid Statements", str(cy["paid_statements"])],
                        ["Closed / Paid Cycles", f"{cy['closed_cycles']} / {cy['paid_cycles']}", "Partially Paid / Pending", f"{cy['partially_paid_statements']} / {cy['pending_statements']}"],
                    ],
                    [58, 30, 58, 32],
                    right_align_cols={1, 3},
                ),
            ]
        )
    )

    # 8. Final Centre Summary
    obs_flow = [Paragraph("8. Final Centre Summary", h2_style)]
    for obs in su["observations"]:
        obs_flow.append(Paragraph(f"• {obs}", body_style))
    story.append(KeepTogether(obs_flow))

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
            *args,
            period_label=period_label,
            generated_label=ov["generated_at"],
            **kwargs,
        ),
    )
    return buf.getvalue()
