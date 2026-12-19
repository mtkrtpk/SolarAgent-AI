"""LangGraph Supervisor-Worker orchestrator for SolarAgent AI."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph

from agents.bill_parser import parse_bill
from agents.financial import calculate_financials
from agents.geometry_cad import calculate_roof_layout
from agents.solar_api import fetch_solar_data
from agents.state import BillData, RoofInput, SolarAgentState

load_dotenv()


def _supervisor_node(state: SolarAgentState) -> dict:
    """Supervisor checkpoint node (routing handled via conditional edges)."""
    return {}


def _route_next(state: SolarAgentState) -> str:
    if state.get("error"):
        return END
    if "bill_data" not in state:
        return "bill_parser"
    if "solar_data" not in state:
        return "solar_api"
    if "geometry_result" not in state:
        return "geometry_cad"
    if "financial_result" not in state:
        return "financial"
    if "executive_summary" not in state:
        return "summarizer"
    return END


def _bill_parser_node(state: SolarAgentState) -> dict:
    bill = state.get("bill_override") or parse_bill(state.get("bill_file_path"))
    log = (
        f"[BillParser:{bill.source}] {bill.subscriber_name} ({bill.city}) | "
        f"Yıllık Tüketim: {bill.annual_consumption_kwh:,.0f} kWh | "
        f"Birim Fiyat: {bill.unit_price_tl:.2f} TL/kWh"
    )
    return {"bill_data": bill, "logs": [log]}


def _solar_api_node(state: SolarAgentState) -> dict:
    roof = state.get("roof_input") or RoofInput()
    solar = fetch_solar_data(
        latitude=roof.latitude,
        longitude=roof.longitude,
        tilt_deg=roof.tilt_deg,
        azimuth_deg=roof.azimuth_deg,
    )
    log = (
        f"[SolarAPI:{solar.source}] Konum ({solar.latitude:.4f}°K, {solar.longitude:.4f}°D) | "
        f"Işınım: {solar.annual_irradiation_kwh_m2:,.0f} kWh/m² | "
        f"Güneş Açısı (Yaz/Kış): {solar.summer_noon_angle_deg}°/{solar.winter_noon_angle_deg}° | "
        f"Isı Kaybı: %{solar.temp_loss_percent:.1f} | Net: {solar.annual_kwh_per_kwp:,.1f} kWh/kWp"
    )
    return {"solar_data": solar, "logs": [log]}


def _geometry_cad_node(state: SolarAgentState) -> dict:
    roof = state.get("roof_input") or RoofInput()
    output_dir = state.get("output_dir") or "outputs"
    geometry = calculate_roof_layout(roof, output_dir=output_dir)
    mode_tag = "AraziGES" if geometry.installation_type == "land_parcel" else "ÇatıGES"
    log = (
        f"[GeometryCAD:{mode_tag}] Net: {geometry.net_usable_area_m2:,.1f} m² | "
        f"{geometry.panel_count}×{geometry.panel_watt_p}Wp ({geometry.system_kwp:.2f} kWp) | "
        f"İnverter: {geometry.inverter_summary}"
    )
    return {"geometry_result": geometry, "logs": [log]}


def _financial_node(state: SolarAgentState) -> dict:
    output_dir = state.get("output_dir") or "outputs"
    roof = state.get("roof_input")
    financial = calculate_financials(
        bill=state["bill_data"],
        solar=state["solar_data"],
        geometry=state["geometry_result"],
        output_dir=output_dir,
        roof_input=roof,
    )
    log = (
        f"[Financial:reportlab] Yıllık Tasarruf: {financial.annual_savings_tl:,.0f} TL | "
        f"CAPEX: ${financial.capex_usd:,.0f} | Amortisman: {financial.payback_years:.2f} yıl"
    )
    return {"financial_result": financial, "logs": [log]}


def _build_deterministic_summary(state: SolarAgentState) -> str:
    bill = state["bill_data"]
    geom = state["geometry_result"]
    fin = state["financial_result"]
    mode_txt = "arazi parseline" if geom.installation_type == "land_parcel" else "çatı alanına"
    return (
        f"{bill.subscriber_name} ({bill.city}) projesi kapsamında {geom.net_usable_area_m2:,.1f} m² net {mode_txt} "
        f"{geom.panel_count} adet {geom.panel_watt_p}W panel ({geom.system_kwp:,.2f} kWp DC / {geom.inverter_kw_ac:.0f} kW AC) yerleştirildi. "
        f"Sistem yılda {fin.annual_production_kwh:,.0f} kWh elektrik üreterek {fin.annual_savings_tl:,.0f} TL "
        f"tasarruf sağlar ve {fin.payback_years:.2f} yılda yatırım maliyetini amorti eder."
    )


def _summarizer_node(state: SolarAgentState) -> dict:
    """Generate a concise executive summary using LLM if available, else deterministic."""
    fallback_summary = _build_deterministic_summary(state)
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            from google import genai

            client = genai.Client(api_key=gemini_key)
            model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            prompt = (
                "Aşağıdaki doğrulanmış mühendislik ve finans verilerini kullanarak müşteri için "
                "3 cümlelik profesyonel bir Türkçe yönetici özeti yaz (sayıları değiştirme):\n"
                f"{fallback_summary}"
            )
            resp = client.models.generate_content(model=model_name, contents=prompt)
            text = (resp.text or "").strip()
            if text:
                return {
                    "executive_summary": text,
                    "logs": ["[Summarizer:gemini] Yönetici özeti oluşturuldu."],
                }
        except Exception:
            pass

    return {
        "executive_summary": fallback_summary,
        "logs": ["[Summarizer:deterministic] Yönetici özeti oluşturuldu."],
    }


def build_solar_graph():
    """Compile the LangGraph Supervisor-Worker StateGraph."""
    graph = StateGraph(SolarAgentState)
    graph.add_node("supervisor", _supervisor_node)
    graph.add_node("bill_parser", _bill_parser_node)
    graph.add_node("solar_api", _solar_api_node)
    graph.add_node("geometry_cad", _geometry_cad_node)
    graph.add_node("financial", _financial_node)
    graph.add_node("summarizer", _summarizer_node)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        _route_next,
        {
            "bill_parser": "bill_parser",
            "solar_api": "solar_api",
            "geometry_cad": "geometry_cad",
            "financial": "financial",
            "summarizer": "summarizer",
            END: END,
        },
    )
    for worker in ("bill_parser", "solar_api", "geometry_cad", "financial", "summarizer"):
        graph.add_edge(worker, "supervisor")

    return graph.compile()


def run_solar_pipeline(
    bill_file_path: Optional[str] = None,
    roof_input: Optional[RoofInput] = None,
    output_dir: Optional[str] = None,
    bill_override: Optional[BillData] = None,
) -> SolarAgentState:
    """Execute the full SolarAgent AI multi-agent workflow."""
    resolved_output = output_dir or str(Path(__file__).resolve().parent.parent / "outputs")
    app = build_solar_graph()
    initial_state: SolarAgentState = {
        "bill_file_path": bill_file_path,
        "roof_input": roof_input or RoofInput(),
        "output_dir": resolved_output,
        "logs": [],
    }
    if bill_override is not None:
        initial_state["bill_override"] = bill_override
    return app.invoke(initial_state)
