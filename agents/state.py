"""Pydantic data models and LangGraph state definition for SolarAgent AI."""

from __future__ import annotations

import operator
from typing import Annotated, Literal, Optional, TypedDict

from pydantic import BaseModel, Field

PANEL_SPECS: dict[int, tuple[float, float]] = {
    450: (1.038, 2.094),
    550: (1.134, 2.278),
    585: (1.134, 2.278),  # N-Type TOPCon M10
    600: (1.134, 2.382),  # N-Type TOPCon G12R
    620: (1.134, 2.382),  # N-Type TOPCon 620W Bifacial
    650: (1.303, 2.384),  # G12 650W Bifacial
    700: (1.303, 2.384),  # G12 700W N-Type Bifacial
}


class BillData(BaseModel):
    """Structured electricity bill data extracted by Vision LLM or fallback."""

    subscriber_name: str = Field(..., description="Customer or company name on the bill")
    city: str = Field(..., description="City or province of the facility")
    monthly_consumption_kwh: float = Field(..., gt=0, description="Monthly electricity usage in kWh")
    annual_consumption_kwh: float = Field(..., gt=0, description="Estimated annual electricity usage in kWh")
    unit_price_tl: float = Field(..., gt=0, description="Effective electricity unit price in TL/kWh")
    tariff_type: str = Field(default="Sanayi / Ticarethane", description="Tariff category")
    billing_period: str = Field(default="2026-10", description="Billing period label")
    source: Literal["gemini_vision", "openai_vision", "demo_fallback"] = Field(
        default="demo_fallback",
        description="Origin of the extracted bill data",
    )


class RoofInput(BaseModel):
    """User-confirmed roof or land-parcel geometry and engineering parameters."""

    installation_type: Literal["rooftop", "land_parcel"] = Field(
        default="rooftop",
        description="'rooftop' (Çatı GES) or 'land_parcel' (Arazi/Parsel GES)",
    )
    polygon_coords: list[tuple[float, float]] = Field(
        default_factory=lambda: [(0.0, 0.0), (40.0, 0.0), (36.0, 32.0), (4.0, 32.0)],
        min_length=3,
        description="Outer boundary vertices in meters",
    )
    extra_polygons: list[list[tuple[float, float]]] = Field(
        default_factory=list,
        description="Additional parcel polygons in local meters (multi-parcel projects)",
    )
    merge_parcels: bool = Field(
        default=True,
        description="Merge/weld adjacent parcels (tevhid) before applying perimeter setback",
    )
    obstacle_polygons: list[list[tuple[float, float]]] = Field(
        default_factory=list,
        description="List of obstacle polygons (chimneys, skylights, HVAC, rocks) in meters",
    )
    latitude: float = Field(default=37.8746, ge=-90.0, le=90.0, description="Site latitude")
    longitude: float = Field(default=32.4932, ge=-180.0, le=180.0, description="Site longitude")
    azimuth_deg: float = Field(default=0.0, ge=-180.0, le=180.0, description="PVGIS azimuth (0=South)")
    tilt_deg: float = Field(default=15.0, ge=0.0, le=90.0, description="Panel tilt angle in degrees")
    align_to_roof_edge: bool = Field(
        default=True,
        description="Align panels parallel to the longest roof edge in rooftop mode",
    )
    roof_type: Literal["flat", "gable", "shed"] = Field(
        default="flat",
        description="Rooftop structure type: 'flat' (Düz), 'gable' (Üçgen/Beşik), or 'shed' (Tek Eğimli)",
    )
    roof_pitch_deg: float = Field(
        default=18.0,
        ge=0.0,
        le=45.0,
        description="Roof surface pitch angle in degrees for gable/shed roofs",
    )
    gable_use_both_sides: bool = Field(
        default=True,
        description="Place panels on both slopes of a gable roof (False skips the back/north slope)",
    )
    obstacle_margin_ratio: float = Field(
        default=0.20,
        ge=0.0,
        lt=0.80,
        description="Safety/perimeter allowance ratio for rooftop mode (default 20%)",
    )
    land_setback_m: float = Field(
        default=5.0,
        ge=0.5,
        le=25.0,
        description="Perimeter zoning/fence setback in meters for land_parcel mode",
    )
    panel_width_m: float = Field(default=1.134, gt=0, description="PV panel width in meters")
    panel_height_m: float = Field(default=2.278, gt=0, description="PV panel height in meters")
    panel_watt_p: int = Field(default=550, gt=0, description="Single panel nominal power in Wp")
    row_spacing_m: float = Field(default=0.50, ge=0, description="Inter-row spacing in meters (rooftop)")
    col_spacing_m: float = Field(default=0.05, ge=0, description="Inter-column clamp gap in meters")
    table_layout: Literal["AUTO", "2P", "1P", "2L"] = Field(
        default="AUTO",
        description="Ground-mount steel table configuration (AUTO selects highest-yield layout among 2P/2L/1P)",
    )
    land_row_gap_m: Optional[float] = Field(
        default=None,
        ge=0.5,
        le=20.0,
        description="Manual inter-row corridor in meters for land GES; None = auto Dec 21 shading",
    )
    service_gap_every: int = Field(
        default=20,
        ge=4,
        le=80,
        description="Insert a maintenance corridor every N columns along a land table row",
    )
    service_gap_m: float = Field(
        default=1.50,
        ge=0.0,
        le=10.0,
        description="Width of maintenance corridor in meters",
    )
    company_name: str = Field(
        default="SolarAgent Mühendislik A.Ş.",
        description="EPC company name printed on the client PDF proposal",
    )
    custom_capex_usd_per_kwp: Optional[float] = Field(
        default=None,
        gt=0,
        description="Optional EPC override for turnkey cost ($/kWp); None = automatic scale tier",
    )
    extra_capex_usd: float = Field(
        default=0.0,
        ge=0.0,
        description="Optional extra CAPEX in USD (transformer kiosk, ENH grid line, earthworks, fence)",
    )
    target_dc_ac_ratio: float = Field(
        default=1.18,
        ge=1.00,
        le=1.35,
        description="Target DC/AC inverter loading ratio (typically 1.10–1.25)",
    )
    mv_voltage_kv: float = Field(
        default=34.5,
        description="Medium-voltage grid level in kV (34.5, 31.5, or 15.8)",
    )
    transformer_type: Literal["auto", "oil_hermetic", "dry_cast"] = Field(
        default="auto",
        description="Transformer insulation type: auto (oil for land, dry for rooftop), oil_hermetic, or dry_cast",
    )
    enh_distance_m: float = Field(
        default=0.0,
        ge=0.0,
        le=20000.0,
        description="Distance to nearest MV grid pole (ENH line) in meters",
    )
    discount_pct: float = Field(
        default=0.0,
        ge=0.0,
        le=40.0,
        description="Optional commercial proposal discount percentage (%)",
    )


class SolarData(BaseModel):
    """Solar irradiance, sun angles, and temperature losses from PVGIS API or fallback."""

    latitude: float
    longitude: float
    annual_kwh_per_kwp: float = Field(..., gt=0, description="Annual specific yield (kWh / kWp)")
    annual_irradiation_kwh_m2: float = Field(default=1850.0, gt=0, description="In-plane solar irradiation H(i)_y (kWh/m²/yr)")
    daily_irradiation_kwh_m2: float = Field(default=5.07, gt=0, description="Average daily irradiation H(i)_d (kWh/m²/day)")
    temp_loss_percent: float = Field(default=-7.5, description="PVGIS thermal/irradiance loss l_tg (%)")
    angle_loss_percent: float = Field(default=-2.8, description="PVGIS angle-of-incidence reflection loss l_aoi (%)")
    total_loss_percent: float = Field(default=-22.0, description="Total system + thermal loss l_total (%)")
    avg_ambient_temp_c: float = Field(default=14.5, description="Estimated annual average daytime ambient temperature (°C)")
    summer_noon_angle_deg: float = Field(default=75.5, description="Solar elevation at noon on June 21 (°)")
    equinox_noon_angle_deg: float = Field(default=52.1, description="Solar elevation at noon on March/Sept 21 (°)")
    winter_noon_angle_deg: float = Field(default=28.7, description="Solar elevation at noon on Dec 21 (°)")
    monthly_kwh_per_kwp: list[float] = Field(
        default_factory=list,
        description="12-month specific yield breakdown (kWh / kWp)",
    )
    optimal_tilt_deg: float = Field(default=30.0, description="Recommended tilt angle")
    climate_note: str = Field(default="", description="Human-readable regional solar & thermal explanation")
    source: Literal["pvgis_api", "demo_fallback"] = Field(default="demo_fallback")


class GeometryResult(BaseModel):
    """Deterministic Shapely panel layout, inverter sizing, and ezdxf CAD output."""

    installation_type: Literal["rooftop", "land_parcel"] = Field(default="rooftop")
    gross_area_m2: float = Field(..., ge=0)
    net_usable_area_m2: float = Field(..., ge=0)
    usable_polygon_coords: list[tuple[float, float]] = Field(default_factory=list)
    outer_polygons: list[list[tuple[float, float]]] = Field(default_factory=list)
    usable_polygons: list[list[tuple[float, float]]] = Field(default_factory=list)
    obstacle_polygons: list[list[tuple[float, float]]] = Field(default_factory=list)
    panel_count: int = Field(..., ge=0)
    panel_watt_p: int = Field(default=550)
    system_kwp: float = Field(..., ge=0)
    alignment_angle_deg: float = Field(default=0.0)
    roof_type: str = Field(default="flat")
    roof_pitch_deg: float = Field(default=0.0)
    ridge_line: list[tuple[float, float]] = Field(default_factory=list)
    panel_sides: list[int] = Field(default_factory=list)
    inter_row_gap_m: float = Field(default=0.0)
    table_layout: str = Field(default="2P")
    inverter_kw_ac: float = Field(default=0.0, ge=0)
    dc_ac_ratio: float = Field(default=1.18, ge=0)
    inverter_summary: str = Field(default="")
    string_count: int = Field(default=0, ge=0)
    mv_voltage_kv: float = Field(default=34.5)
    transformer_kva: int = Field(default=0, ge=0)
    transformer_count: int = Field(default=0, ge=0)
    transformer_type_label: str = Field(default="Yağlı Tip Hermetik (ONAN)")
    mv_cell_summary: str = Field(default="")
    lv_current_a: float = Field(default=0.0, ge=0)
    mv_current_a: float = Field(default=0.0, ge=0)
    enh_distance_m: float = Field(default=0.0, ge=0)
    enh_estimated_usd: float = Field(default=0.0, ge=0)
    transformer_summary: str = Field(default="")
    transformer_estimated_usd: float = Field(default=0.0, ge=0)
    transformer_boxes: list[list[tuple[float, float]]] = Field(default_factory=list)
    inverter_positions: list[tuple[float, float]] = Field(default_factory=list)
    cable_routes: list[list[tuple[float, float]]] = Field(default_factory=list)
    bom_summary: list[dict[str, str]] = Field(default_factory=list)
    panel_polygons: list[list[tuple[float, float]]] = Field(default_factory=list)
    dxf_path: str = Field(..., description="Generated AutoCAD/SolidWorks DXF file path")


class FinancialResult(BaseModel):
    """Deterministic CAPEX, savings, ROI, and PDF proposal output."""

    system_kwp: float = Field(..., ge=0)
    capex_usd_per_kwp: float = Field(default=700.0, gt=0)
    annual_production_kwh: float = Field(..., ge=0)
    annual_consumption_kwh: float = Field(..., gt=0)
    self_consumption_ratio: float = Field(..., ge=0, le=1.0)
    annual_savings_tl: float = Field(..., ge=0)
    capex_usd: float = Field(..., ge=0)
    base_capex_usd: float = Field(default=0.0, ge=0)
    extra_capex_usd: float = Field(default=0.0, ge=0)
    discount_pct: float = Field(default=0.0, ge=0)
    pricing_tier_label: str = Field(default="")
    capex_tl: float = Field(..., ge=0)
    usd_try_rate: float = Field(..., gt=0)
    payback_years: float = Field(..., ge=0)
    roi_25_year_percent: float = Field(...)
    co2_offset_tons_per_year: float = Field(..., ge=0)
    pdf_path: str = Field(..., description="Generated client proposal PDF path")


class TerrainData(BaseModel):
    """Satellite DEM elevation grid & slope/aspect engineering report for 3D terrain rendering."""

    min_elevation_m: float = Field(default=0.0)
    max_elevation_m: float = Field(default=0.0)
    elevation_diff_m: float = Field(default=0.0)
    avg_slope_percent: float = Field(default=0.0)
    max_slope_percent: float = Field(default=0.0)
    aspect_label: str = Field(default="Düz Arazi")
    suitability_note: str = Field(default="")
    grid_nx: int = Field(default=0)
    grid_ny: int = Field(default=0)
    grid_x_min: float = Field(default=0.0)
    grid_x_max: float = Field(default=0.0)
    grid_y_min: float = Field(default=0.0)
    grid_y_max: float = Field(default=0.0)
    elevations_rel_m: list[list[float]] = Field(default_factory=list)
    source: Literal["open_meteo_dem", "demo_fallback"] = Field(default="demo_fallback")


class SolarAgentState(TypedDict, total=False):
    """LangGraph shared state across Supervisor and Worker nodes."""

    bill_file_path: Optional[str]
    bill_override: Optional[BillData]
    roof_input: RoofInput
    output_dir: str
    bill_data: BillData
    solar_data: SolarData
    geometry_result: GeometryResult
    financial_result: FinancialResult
    executive_summary: str
    logs: Annotated[list[str], operator.add]
    error: Optional[str]
