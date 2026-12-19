"""SolarAgent AI — B2B Solar EPC Pre-Feasibility & CAD Automation Platform."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

from agents.state import RoofInput
from agents.supervisor import run_solar_pipeline

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent
SAMPLE_BILLS_DIR = PROJECT_ROOT / "assets" / "sample_bills"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

CITY_PRESETS: dict[str, tuple[float, float]] = {
    "Konya (OSB)": (37.8746, 32.4932),
    "İzmir (Kemalpaşa)": (38.4237, 27.1428),
    "Ankara (İvedik)": (39.9334, 32.8597),
    "İstanbul (Tuzla)": (40.8428, 29.3006),
    "Antalya (OSB)": (36.8969, 30.7133),
}

ROOF_PRESETS: dict[str, list[tuple[float, float]]] = {
    "Yamuk Fabrika Çatısı (40m × 32m)": [(0.0, 0.0), (40.0, 0.0), (36.0, 32.0), (4.0, 32.0)],
    "Dikdörtgen Lojistik Depo (45m × 24m)": [(0.0, 0.0), (45.0, 0.0), (45.0, 24.0), (0.0, 24.0)],
    "L-Tipi Üretim Tesisi (36m × 28m)": [
        (0.0, 0.0),
        (36.0, 0.0),
        (36.0, 14.0),
        (20.0, 14.0),
        (20.0, 28.0),
        (0.0, 28.0),
    ],
}

SAMPLE_BILLS: dict[str, tuple[str, str]] = {
    "Konya — Anadolu Tekstil A.Ş. (22.000 kWh/ay)": (
        str(SAMPLE_BILLS_DIR / "konya_tekstil_fatura.png"),
        "Konya (OSB)",
    ),
    "İzmir — Ege Lojistik A.Ş. (18.500 kWh/ay)": (
        str(SAMPLE_BILLS_DIR / "izmir_lojistik_fatura.png"),
        "İzmir (Kemalpaşa)",
    ),
    "Ankara — Başkent Makina Ltd. (14.000 kWh/ay)": (
        str(SAMPLE_BILLS_DIR / "ankara_makina_fatura.png"),
        "Ankara (İvedik)",
    ),
}

MONTH_LABELS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #F1F5F9;
        }
        .block-container {
            padding-top: 1.25rem;
            padding-bottom: 2.5rem;
            max-width: 1380px;
        }
        [data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #E2E8F0;
        }
        .hero-header {
            background: linear-gradient(135deg, #0F172A 0%, #1E3A5F 65%, #1E40AF 100%);
            border-radius: 14px;
            padding: 1.35rem 1.65rem;
            margin-bottom: 1.25rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.12);
        }
        .hero-title {
            font-size: 1.55rem;
            font-weight: 700;
            color: #FFFFFF;
            letter-spacing: -0.02em;
            margin: 0;
        }
        .hero-accent {
            color: #FBBF24;
        }
        .hero-sub {
            font-size: 0.88rem;
            color: #CBD5E1;
            margin: 0.25rem 0 0 0;
        }
        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            padding: 0.4rem 0.85rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            background: rgba(255, 255, 255, 0.12);
            border: 1px solid rgba(255, 255, 255, 0.22);
            color: #F8FAFC;
            white-space: nowrap;
        }
        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #FBBF24;
            display: inline-block;
        }
        .status-dot.live {
            background: #34D399;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 4px solid #2563EB;
            border-radius: 12px;
            padding: 1.05rem 1.2rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            height: 100%;
        }
        .kpi-card.green { border-top-color: #059669; }
        .kpi-card.amber { border-top-color: #D97706; }
        .kpi-card.navy  { border-top-color: #0F172A; }
        .kpi-label {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748B;
            margin-bottom: 0.35rem;
        }
        .kpi-value {
            font-size: 1.65rem;
            font-weight: 800;
            color: #0F172A;
            font-variant-numeric: tabular-nums;
            line-height: 1.2;
        }
        .kpi-sub {
            font-size: 0.8rem;
            color: #475569;
            margin-top: 0.35rem;
        }
        .summary-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 4px solid #D97706;
            border-radius: 10px;
            padding: 1.05rem 1.25rem;
            color: #1E293B;
            font-size: 0.93rem;
            line-height: 1.6;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        }
        .summary-title {
            font-size: 0.78rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #B45309;
            margin-bottom: 0.35rem;
        }
        .log-card {
            display: flex;
            align-items: center;
            gap: 0.75rem;
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 0.65rem 0.95rem;
            margin-bottom: 0.5rem;
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
            font-size: 0.82rem;
            color: #1E293B;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03);
        }
        .log-step {
            background: #EFF6FF;
            color: #1D4ED8;
            font-weight: 700;
            padding: 0.15rem 0.5rem;
            border-radius: 6px;
            font-size: 0.75rem;
        }
        .section-heading {
            font-size: 0.78rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #1E3A5F;
            margin: 0.9rem 0 0.45rem 0;
            padding-bottom: 0.25rem;
            border-bottom: 1px solid #E2E8F0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _build_cad_figure(roof_coords: list[tuple[float, float]], geom) -> go.Figure:
    """Create a dark CAD-blueprint interactive 2D roof & panel layout plot."""
    fig = go.Figure()

    # Gross roof polygon
    rx = [p[0] for p in roof_coords] + [roof_coords[0][0]]
    ry = [p[1] for p in roof_coords] + [roof_coords[0][1]]
    fig.add_trace(
        go.Scatter(
            x=rx,
            y=ry,
            mode="lines",
            name=f"Brüt Çatı ({geom.gross_area_m2:,.1f} m²)",
            line=dict(color="#E2E8F0", width=2.5),
            fill="toself",
            fillcolor="rgba(148, 163, 184, 0.10)",
            hoverinfo="name",
        )
    )

    # Usable area polygon
    if geom.usable_polygon_coords:
        ux = [p[0] for p in geom.usable_polygon_coords] + [geom.usable_polygon_coords[0][0]]
        uy = [p[1] for p in geom.usable_polygon_coords] + [geom.usable_polygon_coords[0][1]]
        fig.add_trace(
            go.Scatter(
                x=ux,
                y=uy,
                mode="lines",
                name=f"Net Alan — %20 Güvenlik Payı ({geom.net_usable_area_m2:,.1f} m²)",
                line=dict(color="#34D399", width=1.8, dash="dash"),
                hoverinfo="name",
            )
        )

    # Batch all PV panels into a single fast Plotly trace
    px_all: list[float | None] = []
    py_all: list[float | None] = []
    for panel in geom.panel_polygons:
        for pt in panel:
            px_all.append(pt[0])
            py_all.append(pt[1])
        px_all.append(panel[0][0])
        py_all.append(panel[0][1])
        px_all.append(None)
        py_all.append(None)

    fig.add_trace(
        go.Scatter(
            x=px_all,
            y=py_all,
            mode="lines",
            name=f"550 Wp PV Paneller ({geom.panel_count} adet | {geom.system_kwp:.2f} kWp)",
            line=dict(color="#38BDF8", width=1.1),
            fill="toself",
            fillcolor="rgba(37, 99, 235, 0.55)",
            hoverinfo="name",
        )
    )

    fig.update_layout(
        height=520,
        margin=dict(l=24, r=24, t=42, b=24),
        plot_bgcolor="#0B132B",
        paper_bgcolor="#0B132B",
        font=dict(color="#E2E8F0"),
        xaxis=dict(
            title="Genişlik (metre)",
            showgrid=True,
            gridcolor="rgba(148, 163, 184, 0.16)",
            zeroline=False,
        ),
        yaxis=dict(
            title="Derinlik (metre)",
            showgrid=True,
            gridcolor="rgba(148, 163, 184, 0.16)",
            zeroline=False,
            scaleanchor="x",
            scaleratio=1,
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=12, color="#F8FAFC"),
            bgcolor="rgba(11, 19, 43, 0.6)",
        ),
    )
    return fig


def _build_monthly_chart(monthly_kwh_per_kwp: list[float], system_kwp: float) -> go.Figure:
    monthly_prod = [round(v * system_kwp, 1) for v in monthly_kwh_per_kwp]
    fig = go.Figure(
        data=[
            go.Bar(
                x=MONTH_LABELS[: len(monthly_prod)],
                y=monthly_prod,
                marker=dict(
                    color=monthly_prod,
                    colorscale=[[0, "#1E3A8A"], [0.5, "#2563EB"], [1, "#F59E0B"]],
                    line=dict(width=0),
                ),
                hovertemplate="%{x}: <b>%{y:,.0f} kWh</b><extra></extra>",
            )
        ]
    )
    fig.update_layout(
        template="plotly_white",
        height=320,
        margin=dict(l=20, r=20, t=38, b=20),
        title=dict(text="Aylık Tahmini Güneş Üretimi (kWh)", font=dict(size=14, color="#0F172A")),
        yaxis=dict(title="kWh", gridcolor="#E2E8F0"),
        xaxis=dict(title=""),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
    )
    return fig


def _build_cashflow_chart(capex_tl: float, annual_savings_tl: float) -> go.Figure:
    years = list(range(0, 26))
    net_cashflow = [round(-capex_tl + annual_savings_tl * y, 0) for y in years]
    fig = go.Figure()
    fig.add_hline(y=0, line_dash="dot", line_color="#64748B", line_width=1.4)
    fig.add_trace(
        go.Scatter(
            x=years,
            y=net_cashflow,
            mode="lines+markers",
            line=dict(color="#059669", width=2.8),
            marker=dict(size=5, color="#047857"),
            fill="tozeroy",
            fillcolor="rgba(5, 150, 105, 0.12)",
            hovertemplate="Yıl %{x}: <b>%{y:,.0f} TL</b><extra></extra>",
            name="Kümülatif Net Nakit Akışı",
        )
    )
    fig.update_layout(
        template="plotly_white",
        height=320,
        margin=dict(l=20, r=20, t=38, b=20),
        title=dict(text="25 Yıllık Kümülatif Nakit Akışı & Amortisman", font=dict(size=14, color="#0F172A")),
        xaxis=dict(title="Yıl", gridcolor="#E2E8F0"),
        yaxis=dict(title="Net Değer (TL)", gridcolor="#E2E8F0"),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
    )
    return fig


def _execute_pipeline(
    bill_path: str | None,
    polygon_coords: list[tuple[float, float]],
    latitude: float,
    longitude: float,
    tilt_deg: float,
    azimuth_deg: float,
    margin_pct: int,
) -> None:
    roof_input = RoofInput(
        polygon_coords=polygon_coords,
        latitude=float(latitude),
        longitude=float(longitude),
        tilt_deg=float(tilt_deg),
        azimuth_deg=float(azimuth_deg),
        obstacle_margin_ratio=margin_pct / 100.0,
    )
    t0 = time.perf_counter()
    result = run_solar_pipeline(
        bill_file_path=bill_path,
        roof_input=roof_input,
        output_dir=str(OUTPUTS_DIR),
    )
    elapsed = round(time.perf_counter() - t0, 2)
    st.session_state["last_result"] = result
    st.session_state["last_roof_coords"] = polygon_coords
    st.session_state["last_elapsed"] = elapsed


def main() -> None:
    st.set_page_config(
        page_title="SolarAgent AI — GES Fizibilite & CAD Platformu",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_styles()

    has_llm_key = bool(os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip())
    dot_cls = "live" if has_llm_key else ""
    mode_label = "Vision LLM + Canlı API" if has_llm_key else "Deterministik Demo Modu"

    st.markdown(
        f"""
        <div class="hero-header">
            <div>
                <p class="hero-title">SolarAgent <span class="hero-accent">AI</span></p>
                <p class="hero-sub">Çoklu Ajan Destekli GES Ön Fizibilite, 2D AutoCAD/SolidWorks Yerleşimi ve Teklif Platformu</p>
            </div>
            <div class="status-badge">
                <span class="status-dot {dot_cls}"></span>
                {mode_label}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Sidebar: Inputs & Human-in-the-Loop Gate ─────────────────────────────
    with st.sidebar:
        st.markdown('<div class="section-heading">1. Elektrik Faturası</div>', unsafe_allow_html=True)
        bill_mode = st.radio(
            "Fatura Kaynağı",
            ["Hazır Örnek Fatura", "Fatura Yükle (PNG/JPG/PDF)"],
            label_visibility="collapsed",
        )

        selected_bill_path: str | None = None
        default_city_key = "Konya (OSB)"

        if bill_mode == "Hazır Örnek Fatura":
            sample_label = st.selectbox("Örnek Tesis Seç", list(SAMPLE_BILLS.keys()))
            selected_bill_path, default_city_key = SAMPLE_BILLS[sample_label]
            if Path(selected_bill_path).is_file():
                with st.expander("Seçili Faturayı Önizle", expanded=False):
                    st.image(selected_bill_path, width="stretch")
        else:
            uploaded = st.file_uploader("Fatura Dosyası", type=["png", "jpg", "jpeg", "pdf"])
            if uploaded is not None:
                suffix = Path(uploaded.name).suffix or ".png"
                tmp_path = Path(tempfile.gettempdir()) / f"solaragent_upload{suffix}"
                tmp_path.write_bytes(uploaded.getvalue())
                selected_bill_path = str(tmp_path)
                if suffix.lower() != ".pdf":
                    with st.expander("Yüklenen Faturayı Önizle", expanded=False):
                        st.image(uploaded, width="stretch")

        st.markdown('<div class="section-heading">2. Saha & Konum Parametreleri</div>', unsafe_allow_html=True)
        city_choice = st.selectbox(
            "Konum Şablonu",
            list(CITY_PRESETS.keys()),
            index=list(CITY_PRESETS.keys()).index(default_city_key),
        )
        preset_lat, preset_lon = CITY_PRESETS[city_choice]
        col_lat, col_lon = st.columns(2)
        latitude = col_lat.number_input("Enlem (Lat)", value=preset_lat, format="%.4f")
        longitude = col_lon.number_input("Boylam (Lon)", value=preset_lon, format="%.4f")

        col_tilt, col_az = st.columns(2)
        tilt_deg = col_tilt.number_input("Panel Eğimi (°)", min_value=0.0, max_value=60.0, value=15.0, step=1.0)
        azimuth_deg = col_az.number_input("Azimut (0=Güney)", min_value=-180.0, max_value=180.0, value=0.0, step=5.0)

        margin_pct = st.slider("Kenar / Baca / Engel Payı (%)", min_value=5, max_value=40, value=20, step=5)

        st.markdown(
            '<div class="section-heading">3. Çatı Poligonu (Human-in-the-Loop)</div>',
            unsafe_allow_html=True,
        )
        roof_preset_name = st.selectbox("Çatı Geometri Şablonu", list(ROOF_PRESETS.keys()))
        base_coords = ROOF_PRESETS[roof_preset_name]
        poly_df = pd.DataFrame(base_coords, columns=["X (m)", "Y (m)"])
        edited_df = st.data_editor(
            poly_df,
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            key=f"poly_editor_{roof_preset_name}",
        )

        st.divider()
        hitl_confirmed = st.checkbox(
            "Çatı köşe koordinatlarını ve saha parametrelerini onaylıyorum.",
            value=True,
        )
        run_clicked = st.button(
            "Fizibilite ve CAD Analizini Çalıştır",
            type="primary",
            width="stretch",
            disabled=not hitl_confirmed,
        )

    # ── Auto-run initial scenario on first load so dashboard is never blank ──
    if "last_result" not in st.session_state or run_clicked:
        clean_df = edited_df.dropna()
        if len(clean_df) < 3:
            st.error("Geçerli bir çatı alanı için en az 3 köşe koordinatı (X, Y) gereklidir.")
            st.stop()

        polygon_coords = [(float(r["X (m)"]), float(r["Y (m)"])) for _, r in clean_df.iterrows()]
        with st.spinner("LangGraph Supervisor ajanları çalıştırılıyor..."):
            _execute_pipeline(
                bill_path=selected_bill_path,
                polygon_coords=polygon_coords,
                latitude=latitude,
                longitude=longitude,
                tilt_deg=tilt_deg,
                azimuth_deg=azimuth_deg,
                margin_pct=margin_pct,
            )

    res = st.session_state["last_result"]
    roof_coords = st.session_state["last_roof_coords"]
    elapsed = st.session_state["last_elapsed"]

    bill = res["bill_data"]
    solar = res["solar_data"]
    geom = res["geometry_result"]
    fin = res["financial_result"]

    # ── KPI Row ──────────────────────────────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">Kurulu Güç & Panel</div>
            <div class="kpi-value">{geom.system_kwp:,.2f} kWp</div>
            <div class="kpi-sub">{geom.panel_count} adet 550 Wp | Net {geom.net_usable_area_m2:,.1f} m²</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"""
        <div class="kpi-card green">
            <div class="kpi-label">Yıllık Tasarruf</div>
            <div class="kpi-value">{fin.annual_savings_tl:,.0f} TL</div>
            <div class="kpi-sub">{fin.annual_production_kwh:,.0f} kWh/yıl ({bill.unit_price_tl:.2f} TL/kWh)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"""
        <div class="kpi-card amber">
            <div class="kpi-label">Amortisman (ROI)</div>
            <div class="kpi-value">{fin.payback_years:.2f} Yıl</div>
            <div class="kpi-sub">25 Yıllık Getiri: %{fin.roi_25_year_percent:,.0f}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k4.markdown(
        f"""
        <div class="kpi-card navy">
            <div class="kpi-label">Anahtar Teslim CAPEX</div>
            <div class="kpi-value">${fin.capex_usd:,.0f}</div>
            <div class="kpi-sub">~{fin.capex_tl:,.0f} TL | {fin.co2_offset_tons_per_year:,.1f} ton CO₂/yıl</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height: 0.9rem;'></div>", unsafe_allow_html=True)

    # ── Executive Summary + Direct Engineering Downloads ─────────────────────
    col_sum, col_dl = st.columns([2.2, 1.0], gap="medium")
    with col_sum:
        st.markdown(
            f"""
            <div class="summary-card">
                <div class="summary-title">Yönetici Özeti — {bill.subscriber_name} ({bill.city})</div>
                {res["executive_summary"]}
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_dl:
        dxf_path = Path(geom.dxf_path)
        pdf_path = Path(fin.pdf_path)
        if dxf_path.is_file():
            st.download_button(
                label="SolidWorks / AutoCAD Çizimi İndir (.dxf)",
                data=dxf_path.read_bytes(),
                file_name=f"{bill.city.lower()}_ges_yerlesim.dxf",
                mime="application/dxf",
                width="stretch",
            )
        if pdf_path.is_file():
            st.download_button(
                label="Müşteri Teklif Raporu İndir (.pdf)",
                data=pdf_path.read_bytes(),
                file_name=f"{bill.city.lower()}_ges_teklif_raporu.pdf",
                mime="application/pdf",
                width="stretch",
            )

    st.markdown("<div style='height: 0.4rem;'></div>", unsafe_allow_html=True)

    # ── Analytical Tabs ──────────────────────────────────────────────────────
    tab_cad, tab_fin, tab_logs = st.tabs(
        ["2D CAD Panel Yerleşimi", "Üretim & Finansal Analiz", f"Ajan Orkestrasyon Logu ({elapsed}s)"]
    )

    with tab_cad:
        st.plotly_chart(_build_cad_figure(roof_coords, geom), width="stretch")
        st.caption(
            f"Deterministik Shapely yerleşimi: Brüt çatı {geom.gross_area_m2:,.1f} m², "
            f"net kullanılabilir alan {geom.net_usable_area_m2:,.1f} m² üzerine {geom.panel_count} adet "
            f"550 Wp (1.134m × 2.278m) panel yerleştirildi ve AutoCAD R2010 (.dxf) dosyasına aktarıldı."
        )

    with tab_fin:
        c_left, c_right = st.columns(2)
        with c_left:
            st.plotly_chart(_build_monthly_chart(solar.monthly_kwh_per_kwp, geom.system_kwp), width="stretch")
        with c_right:
            st.plotly_chart(_build_cashflow_chart(fin.capex_tl, fin.annual_savings_tl), width="stretch")

        summary_table = pd.DataFrame(
            [
                ("Abone / Tesis", f"{bill.subscriber_name} ({bill.city})"),
                ("Tarife & Birim Fiyat", f"{bill.tariff_type} — {bill.unit_price_tl:.2f} TL/kWh"),
                ("Yıllık Tüketim / Üretim", f"{fin.annual_consumption_kwh:,.0f} kWh / {fin.annual_production_kwh:,.0f} kWh"),
                ("Güneş Verisi Kaynağı", f"{solar.annual_kwh_per_kwp:,.1f} kWh/kWp/yıl ({solar.source})"),
                ("Kurulum Maliyeti ($700/kWp)", f"${fin.capex_usd:,.0f} ({fin.capex_tl:,.0f} TL @ {fin.usd_try_rate:.2f})"),
                ("Amortisman & Çevresel Etki", f"{fin.payback_years:.2f} yıl | {fin.co2_offset_tons_per_year:,.1f} ton CO₂/yıl"),
            ],
            columns=["Parametre", "Hesaplanan Değer"],
        )
        st.dataframe(summary_table, width="stretch", hide_index=True)

    with tab_logs:
        st.caption("LangGraph Supervisor-Worker çoklu ajan yürütme adımları:")
        for idx, line in enumerate(res.get("logs", []), start=1):
            st.markdown(
                f'<div class="log-card"><span class="log-step">ADIM {idx}</span><span>{line}</span></div>',
                unsafe_allow_html=True,
            )


if __name__ == "__main__":
    main()
