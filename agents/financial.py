"""Deterministic financial / ROI calculator and branded CAD-embedded PDF proposal generator."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from reportlab.graphics.shapes import Drawing, Polygon as RLPolygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from agents.state import BillData, FinancialResult, GeometryResult, RoofInput, SolarData

DEFAULT_ROOFTOP_CAPEX_USD = 700.0
DEFAULT_LAND_CAPEX_USD = 760.0
CO2_TONS_PER_KWH = 0.00044

_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Verdana.ttf",
    "/Library/Fonts/Arial.ttf",
]


def _register_unicode_font() -> tuple[str, bool]:
    """Register a system TTF font for Turkish characters if available."""
    for font_path in _FONT_CANDIDATES:
        if Path(font_path).is_file():
            try:
                pdfmetrics.registerFont(TTFont("SolarArial", font_path))
                return "SolarArial", True
            except Exception:
                continue
    return "Helvetica", False


def _safe_text(text: str, supports_unicode: bool) -> str:
    if supports_unicode:
        return text
    replacements = str.maketrans("çğıİöşüÇĞÖŞÜ", "cgiIosuCGOSU")
    return text.translate(replacements)


def _build_cad_drawing(
    roof_coords: list[tuple[float, float]],
    geometry: GeometryResult,
    font_name: str,
    unicode_ok: bool,
) -> Drawing:
    """Render a crisp 2D vector CAD blueprint of the site & panels for the PDF."""
    width_pt, height_pt = 515.0, 205.0
    pad = 22.0
    d = Drawing(width_pt, height_pt)

    # Dark blueprint background
    d.add(
        Rect(
            0,
            0,
            width_pt,
            height_pt,
            fillColor=colors.HexColor("#0B132B"),
            strokeColor=colors.HexColor("#1E293B"),
            strokeWidth=1,
        )
    )

    if not roof_coords:
        return d

    outer_list = geometry.outer_polygons if geometry.outer_polygons else ([roof_coords] if roof_coords else [])
    xs = [p[0] for poly in outer_list for p in poly] or [0.0, 1.0]
    ys = [p[1] for poly in outer_list for p in poly] or [0.0, 1.0]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(1e-3, max_x - min_x)
    span_y = max(1e-3, max_y - min_y)

    avail_w = width_pt - 2 * pad
    avail_h = height_pt - 2 * pad - 14.0
    scale = min(avail_w / span_x, avail_h / span_y)
    off_x = pad + (avail_w - span_x * scale) / 2.0
    off_y = pad + (avail_h - span_y * scale) / 2.0

    def flatten(pts: list[tuple[float, float]]) -> list[float]:
        out: list[float] = []
        for x, y in pts:
            out.append(off_x + (x - min_x) * scale)
            out.append(off_y + (y - min_y) * scale)
        return out

    # Outer boundary (all parcels in multi-parcel projects)
    for op in outer_list:
        if len(op) >= 3:
            d.add(
                RLPolygon(
                    flatten(op),
                    fillColor=colors.HexColor("#162238"),
                    strokeColor=colors.HexColor("#E2E8F0"),
                    strokeWidth=1.4,
                )
            )

    # Usable setback boundaries
    usable_list = geometry.usable_polygons if geometry.usable_polygons else ([geometry.usable_polygon_coords] if geometry.usable_polygon_coords else [])
    for up in usable_list:
        if len(up) >= 3:
            d.add(
                RLPolygon(
                    flatten(up),
                    fillColor=None,
                    strokeColor=colors.HexColor("#34D399"),
                    strokeWidth=0.9,
                )
            )

    # Obstacles
    for obs in geometry.obstacle_polygons:
        if len(obs) >= 3:
            d.add(
                RLPolygon(
                    flatten(obs),
                    fillColor=colors.HexColor("#7F1D1D"),
                    strokeColor=colors.HexColor("#F87171"),
                    strokeWidth=0.9,
                )
            )

    # PV Panels (drop stroke on very large fields so blueprint stays crisp and fast)
    p_stroke = 0.0 if geometry.panel_count > 3000 else (0.25 if geometry.panel_count > 500 else 0.45)
    p_stroke_col = None if p_stroke == 0.0 else colors.HexColor("#7DD3FC")
    for panel in geometry.panel_polygons:
        d.add(
            RLPolygon(
                flatten(panel),
                fillColor=colors.HexColor("#2563EB"),
                strokeColor=p_stroke_col,
                strokeWidth=p_stroke,
            )
        )

    # AC Collector Cable Routes
    from reportlab.graphics.shapes import PolyLine
    for route in geometry.cable_routes:
        if len(route) >= 2:
            d.add(
                PolyLine(
                    flatten(route),
                    strokeColor=colors.HexColor("#22D3EE"),
                    strokeWidth=0.75,
                )
            )

    # Transformer Kiosk(s)
    for tr_box in geometry.transformer_boxes:
        if len(tr_box) >= 3:
            d.add(
                RLPolygon(
                    flatten(tr_box),
                    fillColor=colors.HexColor("#F97316"),
                    strokeColor=colors.HexColor("#FFFBEB"),
                    strokeWidth=1.1,
                )
            )

    # String Inverter Stations
    for ix, iy in geometry.inverter_positions:
        inv_sq = [(ix - 0.8, iy - 0.6), (ix + 0.8, iy - 0.6), (ix + 0.8, iy + 0.6), (ix - 0.8, iy + 0.6)]
        d.add(
            RLPolygon(
                flatten(inv_sq),
                fillColor=colors.HexColor("#FACC15"),
                strokeColor=colors.HexColor("#0F172A"),
                strokeWidth=0.5,
            )
        )

    caption = _safe_text(
        f"2D CAD Yerleşim Planı — Brüt: {geometry.gross_area_m2:,.0f} m² | "
        f"Net: {geometry.net_usable_area_m2:,.0f} m² | "
        f"{geometry.panel_count} × {geometry.panel_watt_p} Wp ({geometry.system_kwp:,.2f} kWp)",
        unicode_ok,
    )
    d.add(
        String(
            12,
            height_pt - 15,
            caption,
            fontName=font_name,
            fontSize=8.5,
            fillColor=colors.HexColor("#F8FAFC"),
        )
    )
    return d


def _generate_proposal_pdf(
    bill: BillData,
    solar: SolarData,
    geometry: GeometryResult,
    financial: FinancialResult,
    roof_input: Optional[RoofInput],
    pdf_path: Path,
) -> None:
    """Create a branded 1-page executive solar proposal PDF with 2D CAD layout."""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    font_name, unicode_ok = _register_unicode_font()

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        rightMargin=38,
        leftMargin=38,
        topMargin=32,
        bottomMargin=30,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SolarTitle",
        parent=styles["Title"],
        fontName=font_name,
        fontSize=15,
        leading=19,
        alignment=0,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "SolarSub",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9.2,
        leading=13,
        textColor=colors.HexColor("#475569"),
    )
    sec_style = ParagraphStyle(
        "SolarSec",
        parent=styles["Heading3"],
        fontName=font_name,
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#1E3A5F"),
        spaceBefore=8,
        spaceAfter=4,
    )

    def t(s: str) -> str:
        return _safe_text(s, unicode_ok)

    company_name = roof_input.company_name if roof_input else "SolarAgent Mühendislik A.Ş."
    mode_tr = (
        "Arazi / Parsel GES"
        if geometry.installation_type == "land_parcel"
        else "Çatı Üstü GES"
    )
    roof_coords = roof_input.polygon_coords if roof_input else geometry.usable_polygon_coords

    title_p = Paragraph(t(f"{company_name} — GES Ön Fizibilite ve Yatırım Teklifi"), title_style)
    sub_p = Paragraph(
        t(
            f"<b>Müşteri:</b> {bill.subscriber_name} ({bill.city}) &nbsp;|&nbsp; "
            f"<b>Kurulum Tipi:</b> {mode_tr} &nbsp;|&nbsp; "
            f"<b>Tarife:</b> {bill.tariff_type} ({bill.unit_price_tl:,.2f} TL/kWh)"
        ),
        sub_style,
    )

    # Embed uploaded corporate logo in top-right header if configured by Admin
    cfg = _load_live_pricing()
    logo_path = (cfg.get("logo_path") or "").strip()
    header_flowables: list = []
    if logo_path and Path(logo_path).is_file():
        try:
            ir = ImageReader(logo_path)
            iw, ih = ir.getSize()
            scale = min(112.0 / max(1.0, iw), 38.0 / max(1.0, ih))
            logo_img = RLImage(logo_path, width=iw * scale, height=ih * scale)
            hdr_tbl = Table([[ [title_p, sub_p], logo_img ]], colWidths=[395, 120])
            hdr_tbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]))
            header_flowables.append(hdr_tbl)
        except Exception:
            header_flowables.extend([title_p, sub_p])
    else:
        header_flowables.extend([title_p, sub_p])

    story = [
        *header_flowables,
        Spacer(1, 8),
        _build_cad_drawing(roof_coords, geometry, font_name, unicode_ok),
        Spacer(1, 8),
        Paragraph(t("Mühendislik ve Finansal Fizibilite Özeti"), sec_style),
    ]

    rows = [
        [t("Mühendislik / Finans Parametresi"), t("Hesaplanan Değer")],
        [t("Brüt Saha Alanı / Net Kullanılabilir Alan"), f"{geometry.gross_area_m2:,.1f} m² / {geometry.net_usable_area_m2:,.1f} m²"],
        [t("Panel Konfigürasyonu & Kurulu Güç (DC)"), t(f"{geometry.panel_count} adet × {geometry.panel_watt_p} Wp = {geometry.system_kwp:,.2f} kWp")],
        [t("Önerilen İnverter Gücü & Dizi (String)"), t(f"{geometry.inverter_summary} | {geometry.string_count} Dizi")],
        [t("Trafo Köşkü & OG Bağlantı"), t(f"{geometry.transformer_summary}" + (f" (~${geometry.transformer_estimated_usd:,.0f})" if geometry.transformer_estimated_usd > 0 else ""))],
        [t("Güneş Geliş Açıları (Yaz / Bahar / Kış)"), t(f"{solar.summer_noon_angle_deg}° / {solar.equinox_noon_angle_deg}° / {solar.winter_noon_angle_deg}° (Opt. Eğim: {solar.optimal_tilt_deg}°)")],
        [t("Bölgesel Işınım & Sıcaklık Kaybı (PVGIS)"), t(f"{solar.annual_irradiation_kwh_m2:,.0f} kWh/m²/yıl | Ort. {solar.avg_ambient_temp_c}°C (Isıl Kayıp: %{solar.temp_loss_percent:.1f})")],
        [t("Özgül Güneş Üretimi (Net kWh/kWp)"), t(f"{solar.annual_kwh_per_kwp:,.1f} kWh/kWp/yıl ({solar.source})")],
        [t("Yıllık Elektrik Üretimi / Tesis Tüketimi"), t(f"{financial.annual_production_kwh:,.0f} kWh / {financial.annual_consumption_kwh:,.0f} kWh")],
        [t("Yıllık Elektrik Faturası Tasarrufu"), t(f"{financial.annual_savings_tl:,.0f} TL / yıl")],
        [t(f"Anahtar Teslim Yatırım (${financial.capex_usd_per_kwp:,.0f}/kWp — {financial.pricing_tier_label})"), t(f"${financial.capex_usd:,.0f} (~{financial.capex_tl:,.0f} TL)" + (f" [Ek: +${financial.extra_capex_usd:,.0f}]" if financial.extra_capex_usd > 0 else ""))],
        [t("Amortisman Süresi (Geri Dönüş)"), t(f"{financial.payback_years:.2f} Yıl (25 Yıllık Getiri: %{financial.roi_25_year_percent:,.0f})")],
        [t("Çevresel Etki (Karbon Azaltımı)"), t(f"{financial.co2_offset_tons_per_year:,.1f} ton CO2 / yıl")],
    ]

    table = Table(rows, colWidths=[245, 270])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 9.2),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 5.5),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            t(
                "Bu rapor SolarAgent AI deterministik mühendislik motoru (Shapely CAD, ezdxf R2010 ve PVGIS) "
                "tarafından oluşturulmuştur. Ekli .dxf teknik çizim dosyası SolidWorks ve AutoCAD ile birebir uyumludur."
            ),
            sub_style,
        )
    )
    doc.build(story)


def _load_live_pricing() -> dict:
    """Fetch live Admin-configured pricing & USD/TRY rate from SQLite, with safe fallback."""
    try:
        from agents.auth_db import get_company_settings

        return get_company_settings()
    except Exception:
        return {
            "usd_try_rate": float(os.getenv("USD_TRY_RATE", "34.50")),
            "tier_land_5mw_usd": 530.0,
            "tier_land_2mw_usd": 570.0,
            "tier_land_500kw_usd": 640.0,
            "tier_land_small_usd": DEFAULT_LAND_CAPEX_USD,
            "tier_roof_1mw_usd": 600.0,
            "tier_roof_250kw_usd": 660.0,
            "tier_roof_small_usd": DEFAULT_ROOFTOP_CAPEX_USD,
        }


def recommend_capex_per_kwp(system_kwp: float, installation_type: str) -> tuple[float, str]:
    """Return realistic Turkish EPC turnkey unit cost ($/kWp) by plant scale (Admin-configurable)."""
    cfg = _load_live_pricing()
    if installation_type == "land_parcel":
        if system_kwp >= 5000:
            return float(cfg["tier_land_5mw_usd"]), "Büyük Ölçek (5+ MWp)"
        if system_kwp >= 2000:
            return float(cfg["tier_land_2mw_usd"]), "MW Ölçeği (2–5 MWp)"
        if system_kwp >= 500:
            return float(cfg["tier_land_500kw_usd"]), "Orta Ölçek (0.5–2 MWp)"
        return float(cfg["tier_land_small_usd"]), "Küçük Arazi (<500 kWp)"
    if system_kwp >= 1000:
        return float(cfg["tier_roof_1mw_usd"]), "Büyük Sanayi Çatı (1+ MWp)"
    if system_kwp >= 250:
        return float(cfg["tier_roof_250kw_usd"]), "Orta Sanayi Çatı"
    return float(cfg["tier_roof_small_usd"]), "Standart Çatı GES"


def calculate_financials(
    bill: BillData,
    solar: SolarData,
    geometry: GeometryResult,
    output_dir: str,
    roof_input: Optional[RoofInput] = None,
) -> FinancialResult:
    """Compute CAPEX, annual savings, payback period, and generate CAD-embedded PDF."""
    cfg = _load_live_pricing()
    usd_try_rate = float(cfg.get("usd_try_rate") or os.getenv("USD_TRY_RATE", "34.50"))
    if roof_input and roof_input.custom_capex_usd_per_kwp:
        capex_per_kwp = roof_input.custom_capex_usd_per_kwp
        tier_label = "Manuel EPC Fiyatı"
    else:
        capex_per_kwp, tier_label = recommend_capex_per_kwp(
            geometry.system_kwp, geometry.installation_type
        )

    annual_production = round(geometry.system_kwp * solar.annual_kwh_per_kwp, 2)
    self_consumption_ratio = (
        round(min(1.0, bill.annual_consumption_kwh / annual_production), 4)
        if annual_production > 0
        else 0.0
    )
    annual_savings_tl = round(annual_production * bill.unit_price_tl, 2)
    base_capex_usd = round(geometry.system_kwp * capex_per_kwp, 2)
    extra_capex_usd = round(roof_input.extra_capex_usd if roof_input else 0.0, 2)
    discount_pct = round(float(roof_input.discount_pct if roof_input else 0.0), 2)
    gross_capex_usd = base_capex_usd + extra_capex_usd
    capex_usd = round(gross_capex_usd * (1.0 - discount_pct / 100.0), 2)
    if discount_pct > 0:
        tier_label = f"{tier_label} (-%{discount_pct:g})"
    capex_tl = round(capex_usd * usd_try_rate, 2)
    payback_years = round(capex_tl / annual_savings_tl, 2) if annual_savings_tl > 0 else 0.0
    # Bankable 25-year lifetime savings accounting for 0.5%/year N-Type PV linear degradation
    lifetime_factor_25y = sum((0.995 ** yr) for yr in range(25))
    lifetime_savings_tl = annual_savings_tl * lifetime_factor_25y
    roi_25_year = (
        round(((lifetime_savings_tl - capex_tl) / capex_tl) * 100.0, 1)
        if capex_tl > 0
        else 0.0
    )
    co2_tons = round(annual_production * CO2_TONS_PER_KWH, 2)

    pdf_path = Path(output_dir) / "solar_proposal.pdf"
    result = FinancialResult(
        system_kwp=geometry.system_kwp,
        capex_usd_per_kwp=capex_per_kwp,
        annual_production_kwh=annual_production,
        annual_consumption_kwh=bill.annual_consumption_kwh,
        self_consumption_ratio=self_consumption_ratio,
        annual_savings_tl=annual_savings_tl,
        capex_usd=capex_usd,
        base_capex_usd=base_capex_usd,
        extra_capex_usd=extra_capex_usd,
        discount_pct=discount_pct,
        pricing_tier_label=tier_label,
        capex_tl=capex_tl,
        usd_try_rate=usd_try_rate,
        payback_years=payback_years,
        roi_25_year_percent=roi_25_year,
        co2_offset_tons_per_year=co2_tons,
        pdf_path=str(pdf_path),
    )
    _generate_proposal_pdf(bill, solar, geometry, result, roof_input, pdf_path)
    return result
