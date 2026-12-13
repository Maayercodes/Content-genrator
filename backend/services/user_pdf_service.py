"""
User Account PDF Report Generator for BrandFlux Admin Panel.
Generates a clean, formatted, genuine PDF document (ReportLab) containing
accurate per-user account details, subscription & credit summary, registered
company profile(s), nested Approver accounts, connected social accounts, and
activity summary — without any unrelated user/admin data or raw credentials.
"""
import io
from datetime import datetime
from typing import Dict, Any, List
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)


def _safe(val: Any, fallback: str = "—") -> str:
    if val is None:
        return fallback
    s = str(val).strip()
    if not s:
        return fallback
    return escape(s)


def _fmt_dt(val: Any, fallback: str = "—") -> str:
    if not val:
        return fallback
    if isinstance(val, datetime):
        return val.strftime("%b %d, %Y %H:%M UTC")
    s = str(val).strip()
    if not s or s == "None":
        return fallback
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y %H:%M UTC")
    except Exception:
        return escape(s[:25])


def generate_user_account_pdf(report: Dict[str, Any]) -> bytes:
    """
    Build a professionally styled multi-section PDF document for a single BrandFlux user account.
    Returns raw PDF bytes starting with %PDF-.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"BrandFlux Account Report - {report.get('user', {}).get('email', 'User')}",
        author="BrandFlux Admin Portal",
    )

    styles = getSampleStyleSheet()
    story = []

    brand_dark = colors.HexColor("#0F172A")
    brand_cobalt = colors.HexColor("#2563EB")
    slate_header = colors.HexColor("#F1F5F9")
    slate_row_alt = colors.HexColor("#F8FAFC")
    border_gray = colors.HexColor("#CBD5E1")
    muted_gray = colors.HexColor("#64748B")
    success_green = colors.HexColor("#059669")
    warn_amber = colors.HexColor("#D97706")
    danger_red = colors.HexColor("#DC2626")

    title_style = ParagraphStyle(
        "BFTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=brand_dark,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "BFSubTitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=muted_gray,
    )
    section_heading = ParagraphStyle(
        "BFSectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=brand_cobalt,
        spaceBefore=12,
        spaceAfter=6,
    )
    cell_label = ParagraphStyle(
        "BFCellLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=muted_gray,
    )
    cell_val = ParagraphStyle(
        "BFCellVal",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=brand_dark,
    )
    cell_val_bold = ParagraphStyle(
        "BFCellValBold",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=brand_dark,
    )
    th_style = ParagraphStyle(
        "BFTableHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=brand_dark,
    )
    note_style = ParagraphStyle(
        "BFNote",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        leading=12,
        textColor=muted_gray,
    )
    footer_style = ParagraphStyle(
        "BFFooter",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=muted_gray,
        alignment=1,
    )

    u = report.get("user", {}) or {}
    sub = report.get("subscription", {}) or {}
    brands: List[Dict[str, Any]] = report.get("brands", []) or []
    approvers: List[Dict[str, Any]] = report.get("approvers", []) or []
    platforms: List[Dict[str, Any]] = report.get("connected_platforms", []) or []
    activity = report.get("activity_summary", {}) or {}
    generated_at = _fmt_dt(report.get("generated_at") or datetime.utcnow())

    # Determine status label & color (Non-payment accounts belong under Enterprise, status is ACTIVE)
    if u.get("is_deleted"):
        status_text = "SOFT DELETED"
        status_color = danger_red
    elif u.get("is_suspended"):
        status_text = "SUSPENDED"
        status_color = danger_red
    elif not u.get("is_approved", True):
        status_text = "PENDING APPROVAL"
        status_color = warn_amber
    else:
        status_text = "ACTIVE"
        status_color = success_green

    status_badge_style = ParagraphStyle(
        "BFStatusBadge",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=status_color,
        alignment=2,
    )
    meta_right_style = ParagraphStyle(
        "BFMetaRight",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=muted_gray,
        alignment=2,
    )

    # ─── Top Header Banner ─────────────────────────────────────────────────────
    header_table = Table(
        [
            [
                Paragraph("BRANDFLUX", title_style),
                Paragraph(_safe(status_text), status_badge_style),
            ],
            [
                Paragraph("Customer Account Profile &amp; Subscription Report", subtitle_style),
                Paragraph(f"Generated: {generated_at}", meta_right_style),
            ],
        ],
        colWidths=[108 * mm, 70 * mm],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 3 * mm))
    story.append(HRFlowable(width="100%", thickness=1.2, color=brand_cobalt))
    story.append(Spacer(1, 2 * mm))

    def _kv_table(rows: List[List[Any]]) -> Table:
        tbl = Table(rows, colWidths=[52 * mm, 126 * mm])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), slate_header),
                    ("BACKGROUND", (1, 0), (1, -1), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, border_gray),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        return tbl

    # ─── Section 1: Account & Identity Details ─────────────────────────────────
    story.append(Paragraph("1. ACCOUNT &amp; IDENTITY DETAILS", section_heading))
    account_rows = [
        [Paragraph("Full Name", cell_label), Paragraph(_safe(u.get("full_name"), "Not Specified"), cell_val_bold)],
        [Paragraph("Email Address", cell_label), Paragraph(_safe(u.get("email")), cell_val_bold)],
        [Paragraph("Account ID", cell_label), Paragraph(_safe(u.get("id")), cell_val)],
        [Paragraph("Account Classification", cell_label), Paragraph(_safe(u.get("account_type", "Customer / Creator Account")), cell_val)],
        [
            Paragraph("Verification &amp; Approval", cell_label),
            Paragraph(
                f"Email Verified: {'Yes' if u.get('is_verified', True) else 'No'}  |  "
                f"Admin Approved: {'Yes' if u.get('is_approved') else 'Pending'}",
                cell_val,
            ),
        ],
        [Paragraph("Registered On", cell_label), Paragraph(_fmt_dt(u.get("created_at")), cell_val)],
        [Paragraph("Last Active", cell_label), Paragraph(_fmt_dt(u.get("last_active_at"), "No recent session"), cell_val)],
    ]
    story.append(_kv_table(account_rows))

    # ─── Section 2: Subscription Plan & Credit Allocation ──────────────────────
    story.append(Paragraph("2. SUBSCRIPTION PLAN &amp; CREDIT BALANCE", section_heading))
    allowed_plats_list = sub.get("allowed_platforms") or []
    allowed_plats_str = ", ".join(
        "X (Twitter)" if p == "twitter" else ("TikTok" if p == "tiktok" else p.capitalize())
        for p in allowed_plats_list
    ) or "None"
    resolutions_str = ", ".join(sub.get("supported_resolutions") or ["1K", "2K", "4K"])

    if u.get("is_non_payment"):
        price_display = "Custom / Complimentary ($0.00 / month — Enterprise)"
        credits_display = "Unlimited (Enterprise Custom Allocation)"
    else:
        price_val = sub.get("price_usd")
        if sub.get("is_custom_pricing") and not price_val:
            price_display = "Custom / Negotiable (Enterprise)"
        elif price_val is not None:
            price_display = f"${float(price_val):,.2f} USD / month"
        else:
            price_display = "—"
        credits_display = (
            f"{sub.get('credits_remaining', 0)} available  "
            f"(Monthly Allocation: {sub.get('monthly_credits', 0)} credits  |  "
            f"Used This Cycle: {sub.get('credits_used_this_period', 0)} credits)"
        )

    period_start = _fmt_dt(sub.get("current_period_start"), "—")
    period_end = _fmt_dt(sub.get("current_period_end"), "—")
    billing_cycle_str = f"{period_start}  to  {period_end}" if period_start != "—" else "Not yet initialized"

    sub_rows = [
        [Paragraph("Active Plan", cell_label), Paragraph(_safe(sub.get("plan_name") or u.get("plan")), cell_val_bold)],
        [Paragraph("Monthly Pricing", cell_label), Paragraph(_safe(price_display), cell_val)],
        [Paragraph("Credit Balance", cell_label), Paragraph(_safe(credits_display), cell_val_bold)],
        [Paragraph("Current Billing Cycle", cell_label), Paragraph(_safe(billing_cycle_str), cell_val)],
        [Paragraph("Allowed Social Platforms", cell_label), Paragraph(_safe(allowed_plats_str), cell_val)],
        [Paragraph("Supported Resolutions", cell_label), Paragraph(f"{_safe(resolutions_str)} (1K=1 cr, 2K=2 cr, 4K=4 cr)", cell_val)],
        [
            Paragraph("Company Limit", cell_label),
            Paragraph(
                "Unlimited" if (sub.get("brands_limit", 1) or 1) >= 99999 else f"{sub.get('brands_used', len(brands))} / {sub.get('brands_limit', 1)} active company",
                cell_val,
            ),
        ],
    ]
    if u.get("enterprise_notes"):
        sub_rows.append([Paragraph("Enterprise Notes", cell_label), Paragraph(_safe(u.get("enterprise_notes")), cell_val)])
    story.append(_kv_table(sub_rows))

    # ─── Section 3: Registered Company / Brand Profile(s) ──────────────────────
    story.append(Paragraph("3. REGISTERED COMPANY / BRAND PROFILE", section_heading))
    if not brands:
        story.append(Paragraph("No registered company or brand profile configured on this account.", note_style))
    else:
        b_rows = [
            [
                Paragraph("Company / Brand", th_style),
                Paragraph("Website URL", th_style),
                Paragraph("Industry", th_style),
                Paragraph("Approval Workflow", th_style),
            ]
        ]
        for b in brands:
            b_rows.append(
                [
                    Paragraph(_safe(b.get("name") or b.get("business_name"), "Unnamed Brand"), cell_val_bold),
                    Paragraph(_safe(b.get("website_url"), "No URL"), cell_val),
                    Paragraph(_safe(b.get("industry"), "General"), cell_val),
                    Paragraph("Required" if b.get("require_approval") else "Optional / Off", cell_val),
                ]
            )
        b_tbl = Table(b_rows, colWidths=[48 * mm, 58 * mm, 36 * mm, 36 * mm])
        b_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), slate_header),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, slate_row_alt]),
                    ("GRID", (0, 0), (-1, -1), 0.5, border_gray),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(b_tbl)

    # ─── Section 4: Associated Approver Accounts (Under Parent User) ───────────
    story.append(Paragraph("4. ASSOCIATED APPROVER ACCOUNTS (UNDER PARENT USER)", section_heading))
    if not approvers:
        story.append(
            Paragraph(
                f"No Approver accounts are currently assigned under {_safe(u.get('email'))}.",
                note_style,
            )
        )
    else:
        story.append(
            Paragraph(
                f"The following Approver account(s) belong to parent account {_safe(u.get('email'))} and operate strictly under this parent user's subscription and permissions (no separate plan or credits):",
                note_style,
            )
        )
        story.append(Spacer(1, 2 * mm))
        ap_rows = [
            [
                Paragraph("Approver Name", th_style),
                Paragraph("Approver Email", th_style),
                Paragraph("Assigned Brand", th_style),
                Paragraph("Parent User", th_style),
                Paragraph("Status", th_style),
            ]
        ]
        ap_cell = ParagraphStyle(
            "BFApCell",
            parent=cell_val,
            fontSize=8,
            leading=10.5,
        )
        ap_cell_bold = ParagraphStyle(
            "BFApCellBold",
            parent=cell_val_bold,
            fontSize=8,
            leading=10.5,
        )
        for ap in approvers:
            ap_rows.append(
                [
                    Paragraph(_safe(ap.get("full_name"), "Approver"), ap_cell_bold),
                    Paragraph(_safe(ap.get("email")), ap_cell),
                    Paragraph(_safe(ap.get("brand_name"), "Workspace"), ap_cell),
                    Paragraph(_safe(ap.get("parent_user_email") or u.get("email")), ap_cell),
                    Paragraph(_safe((ap.get("status") or "active").upper()), ap_cell_bold),
                ]
            )
        ap_tbl = Table(ap_rows, colWidths=[30 * mm, 58 * mm, 30 * mm, 42 * mm, 18 * mm])
        ap_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), slate_header),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, slate_row_alt]),
                    ("GRID", (0, 0), (-1, -1), 0.5, border_gray),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(ap_tbl)

    # ─── Section 5: Connected Social Media Accounts ────────────────────────────
    story.append(Paragraph("5. CONNECTED SOCIAL MEDIA ACCOUNTS", section_heading))
    if not platforms:
        story.append(Paragraph("No external social media accounts currently connected.", note_style))
    else:
        cp_rows = [
            [
                Paragraph("Platform", th_style),
                Paragraph("Account Name / Handle", th_style),
                Paragraph("Connection Status", th_style),
                Paragraph("Connected Date", th_style),
            ]
        ]
        for cp in platforms:
            plat_raw = (cp.get("platform") or "").lower()
            plat_label = "X (Twitter)" if plat_raw in ("twitter", "x") else ("TikTok" if plat_raw == "tiktok" else plat_raw.capitalize())
            if not cp.get("is_connected", True):
                conn_status = "Disconnected"
            elif cp.get("is_expired"):
                conn_status = "Token Expired"
            else:
                conn_status = "Connected"
            cp_rows.append(
                [
                    Paragraph(_safe(plat_label), cell_val_bold),
                    Paragraph(_safe(cp.get("account_name"), "Connected Account"), cell_val),
                    Paragraph(_safe(conn_status), cell_val),
                    Paragraph(_fmt_dt(cp.get("connected_at")), cell_val),
                ]
            )
        cp_tbl = Table(cp_rows, colWidths=[38 * mm, 62 * mm, 38 * mm, 40 * mm])
        cp_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), slate_header),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, slate_row_alt]),
                    ("GRID", (0, 0), (-1, -1), 0.5, border_gray),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(cp_tbl)

    # ─── Section 6: Content & Usage Summary ────────────────────────────────────
    story.append(Paragraph("6. CONTENT &amp; USAGE ACTIVITY SUMMARY", section_heading))
    act_rows = [
        [Paragraph("Posts Used (Current Cycle)", cell_label), Paragraph(str(activity.get("posts_used_this_month", 0)), cell_val)],
        [Paragraph("Total Generated Posts", cell_label), Paragraph(str(activity.get("total_generated_posts", 0)), cell_val)],
        [Paragraph("Scheduled Calendar Posts", cell_label), Paragraph(str(activity.get("scheduled_posts_count", 0)), cell_val)],
        [Paragraph("Total AI Generation Calls", cell_label), Paragraph(str(activity.get("total_ai_generations", 0)), cell_val)],
        [Paragraph("Cumulative AI Provider Spend", cell_label), Paragraph(f"${float(activity.get('total_ai_cost', 0.0)):.3f} USD", cell_val)],
    ]
    story.append(_kv_table(act_rows))

    story.append(Spacer(1, 8 * mm))
    story.append(HRFlowable(width="100%", thickness=0.6, color=border_gray))
    story.append(Spacer(1, 3 * mm))
    story.append(
        Paragraph(
            f"Official BrandFlux Administrative User Dossier &bull; Account: {_safe(u.get('email'))} &bull; Confidential — Zero Raw Credentials Included",
            footer_style,
        )
    )

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
