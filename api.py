"""FastAPI backend serving the SolarAgent AI 3D/CAD multi-agent engine & Live TKGM Cadastral API."""

from __future__ import annotations

import base64
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agents.auth_db import (
    add_project_message,
    authenticate_user,
    create_user,
    delete_project,
    delete_user_account,
    get_company_settings,
    get_dashboard_metrics,
    get_project_by_id,
    get_user_by_token,
    init_saas_db,
    list_audit_logs,
    list_project_messages,
    list_projects,
    list_users,
    revoke_token,
    save_project,
    set_company_logo,
    update_company_settings,
    update_project_meta,
    update_user_account,
)
from agents.assistant_bot import generate_assistant_reply
from agents.bill_parser import parse_bill
from agents.parcel_utils import (
    geocode_turkish_query,
    lookup_tkgm_by_names,
    parse_parcel_file,
    project_site_polygons,
    tkgm_get_parcel_by_coord,
    tkgm_get_parcel_by_id,
    tkgm_list_districts,
    tkgm_list_mahalleler,
    tkgm_list_provinces,
)
from agents.state import BillData, RoofInput, TerrainData
from agents.supervisor import run_solar_pipeline
from agents.terrain_api import fetch_site_terrain

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS_DIR = PROJECT_ROOT / "assets"
SAMPLE_BILLS_DIR = ASSETS_DIR / "sample_bills"
SAMPLE_PARCELS_DIR = ASSETS_DIR / "sample_parcels"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
WEB_DIR = PROJECT_ROOT / "web"

OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
init_saas_db()

app = FastAPI(
    title="SolarAgent AI API",
    description="Multi-Agent Rooftop & Land Parcel Solar EPC 3D/CAD Feasibility + Live TKGM + B2B SaaS CRM Engine",
    version="4.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    installation_type: Literal["rooftop", "land_parcel"] = "rooftop"
    latlon_outer: Optional[list[tuple[float, float]]] = None
    latlon_extra: list[list[tuple[float, float]]] = Field(default_factory=list)
    latlon_obstacles: list[list[tuple[float, float]]] = Field(default_factory=list)
    merge_parcels: bool = True
    polygon_coords: Optional[list[tuple[float, float]]] = None
    extra_polygons: list[list[tuple[float, float]]] = Field(default_factory=list)
    obstacle_polygons: list[list[tuple[float, float]]] = Field(default_factory=list)
    latitude: float = 37.8746
    longitude: float = 32.4932
    tilt_deg: float = 15.0
    azimuth_deg: float = 0.0
    align_to_roof_edge: bool = True
    roof_type: Literal["flat", "gable", "shed"] = "flat"
    roof_pitch_deg: float = 18.0
    gable_use_both_sides: bool = True
    obstacle_margin_ratio: float = 0.20
    land_setback_m: float = 5.0
    panel_watt_p: int = 550
    panel_width_m: Optional[float] = None
    panel_height_m: Optional[float] = None
    row_spacing_m: float = 0.50
    col_spacing_m: float = 0.05
    table_layout: Literal["AUTO", "2P", "1P", "2L"] = "AUTO"
    land_row_gap_m: Optional[float] = None
    service_gap_every: int = 20
    service_gap_m: float = 1.50
    company_name: str = "SolarAgent Mühendislik A.Ş."
    custom_capex_usd_per_kwp: Optional[float] = None
    extra_capex_usd: float = 0.0
    discount_pct: float = 0.0
    target_dc_ac_ratio: float = 1.18
    mv_voltage_kv: float = 34.5
    transformer_type: Literal["auto", "oil_hermetic", "dry_cast"] = "auto"
    enh_distance_m: float = 0.0
    bill_preset_id: Optional[str] = "konya"
    uploaded_bill_path: Optional[str] = None
    bill_override: Optional[BillData] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class UserCreateRequest(BaseModel):
    email: str
    full_name: str
    password: str
    role: Literal["admin", "engineer", "sales"] = "sales"
    title: str = ""


class UserUpdateRequest(BaseModel):
    role: Optional[Literal["admin", "engineer", "sales"]] = None
    title: Optional[str] = None
    is_active: Optional[bool] = None
    new_password: Optional[str] = None


class CompanySettingsUpdateRequest(BaseModel):
    company_name: Optional[str] = None
    usd_try_rate: Optional[float] = None
    tier_land_5mw_usd: Optional[float] = None
    tier_land_2mw_usd: Optional[float] = None
    tier_land_500kw_usd: Optional[float] = None
    tier_land_small_usd: Optional[float] = None
    tier_roof_1mw_usd: Optional[float] = None
    tier_roof_250kw_usd: Optional[float] = None
    tier_roof_small_usd: Optional[float] = None
    sales_max_discount_pct: Optional[float] = None
    enabled_panel_watts: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None


class ProjectSaveRequest(BaseModel):
    title: str = ""
    customer_name: str = ""
    city: str = ""
    parcel_label: str = ""
    status: str = "draft"
    discount_pct: float = 0.0
    notes: str = ""
    request_payload: dict[str, Any] = Field(default_factory=dict)
    result_summary: dict[str, Any] = Field(default_factory=dict)


class ProjectMetaPatchRequest(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    discount_pct: Optional[float] = None
    notes: Optional[str] = None


class ProjectMessageCreateRequest(BaseModel):
    message: str = ""
    decision: Literal["", "request_approval", "approve", "revision"] = ""


class AssistantChatRequest(BaseModel):
    message: str
    history: list[dict[str, str]] = Field(default_factory=list)
    page: str = "studio"
    project_context: Optional[dict[str, Any]] = None


class ParcelLookupRequest(BaseModel):
    mahalle_id: Optional[int] = None
    il: str = ""
    ilce: str = ""
    mahalle: str = ""
    ada: str = "0"
    parsel: str
    
PRESET_SCENARIOS = [
    {
        "id": "konya_rooftop",
        "label": "Örnek 1: Fabrika Çatısı + Baca Engeli (157 kWp)",
        "installation_type": "rooftop",
        "bill_preset_id": "konya",
        "bill_image_url": "/assets/sample_bills/konya_tekstil_fatura.png",
        "tilt_deg": 15.0,
        "panel_watt_p": 550,
        "latlon_outer": [
            (37.94910, 32.57320),
            (37.94910, 32.57372),
            (37.94940, 32.57367),
            (37.94940, 32.57325),
        ],
        "latlon_obstacles": [
            [
                (37.94922, 32.57343),
                (37.94922, 32.57349),
                (37.94927, 32.57349),
                (37.94927, 32.57343),
            ]
        ],
    },
    {
        "id": "konya_real_tkgm_irregular",
        "label": "Örnek 2: Gerçek TKGM Yamuk Parsel — Karatay 19410/10 (24.5 Dönüm)",
        "installation_type": "land_parcel",
        "bill_preset_id": "konya",
        "bill_image_url": "/assets/sample_bills/konya_tekstil_fatura.png",
        "tilt_deg": 30.0,
        "panel_watt_p": 600,
        "latlon_outer": [
            (37.87537, 32.57337),
            (37.87531, 32.57332),
            (37.87525, 32.57335),
            (37.87481, 32.57377),
            (37.87447, 32.57410),
            (37.87439, 32.57419),
            (37.87438, 32.57431),
            (37.87443, 32.57444),
            (37.87518, 32.57548),
            (37.87528, 32.57555),
            (37.87539, 32.57554),
            (37.87598, 32.57497),
            (37.87603, 32.57485),
            (37.87601, 32.57472),
            (37.87547, 32.57351),
        ],
        "latlon_obstacles": [],
        "parcel_meta": {
            "il": "Konya",
            "ilce": "Karatay",
            "mahalle": "Mezbaha(Fetih)",
            "ada": "19410",
            "parsel": "10",
            "pafta": "18R1",
            "tapu_alani_str": "24.511,38",
            "donum": 24.51,
            "nitelik": "Arsa (Resmi TKGM Poligonu)",
        },
    },
    {
        "id": "izmir_angled_rooftop",
        "label": "Örnek 3: Açılı Lojistik Depo Çatısı (220 kWp)",
        "installation_type": "rooftop",
        "bill_preset_id": "izmir",
        "bill_image_url": "/assets/sample_bills/izmir_lojistik_fatura.png",
        "tilt_deg": 12.0,
        "panel_watt_p": 550,
        "latlon_outer": [
            (38.45810, 27.36510),
            (38.45824, 27.36568),
            (38.45854, 27.36556),
            (38.45840, 27.36498),
        ],
        "latlon_obstacles": [],
    },
]

BILL_PRESET_MAP = {
    "konya": str(SAMPLE_BILLS_DIR / "konya_tekstil_fatura.png"),
    "izmir": str(SAMPLE_BILLS_DIR / "izmir_lojistik_fatura.png"),
    "ankara": str(SAMPLE_BILLS_DIR / "ankara_makina_fatura.png"),
}


def _extract_token(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    cookie_tok = request.cookies.get("sa_session", "").strip()
    return cookie_tok or None


def _current_user(request: Request) -> Optional[dict[str, Any]]:
    return get_user_by_token(_extract_token(request))


def _require_user(request: Request) -> dict[str, Any]:
    user = _current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Bu işlem için kurumsal giriş yapmalısınız.")
    return user


def _require_admin(request: Request) -> dict[str, Any]:
    user = _require_user(request)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Bu işlem yalnızca Sistem Yöneticisi (Admin) yetkisiyle yapılabilir.")
    return user


@app.get("/api/health")
def get_health() -> dict:
    has_llm = bool(os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip())
    return {"status": "ok", "has_llm_key": has_llm, "version": "4.0.0"}


@app.get("/api/presets")
def get_presets() -> dict:
    has_llm = bool(os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip())
    settings = get_company_settings()
    return {
        "has_llm_key": has_llm,
        "scenarios": PRESET_SCENARIOS,
        "panel_options": settings.get("panel_options", [550, 585, 600, 620, 650, 700]),
        "company_settings": settings,
    }


# ── B2B SaaS Authentication, RBAC, Admin & CRM Endpoints ────────────────────

@app.post("/api/auth/login")
def api_auth_login(req: LoginRequest, response: Response) -> dict:
    auth_res = authenticate_user(req.email, req.password)
    if not auth_res:
        raise HTTPException(status_code=401, detail="E-posta veya şifre hatalı ya da hesap pasif.")
    response.set_cookie(
        key="sa_session",
        value=auth_res["token"],
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
        path="/",
    )
    return {
        "token": auth_res["token"],
        "expires_at": auth_res["expires_at"],
        "user": auth_res["user"],
        "company_settings": get_company_settings(),
    }


@app.post("/api/auth/logout")
def api_auth_logout(request: Request, response: Response) -> dict:
    revoke_token(_extract_token(request))
    response.delete_cookie(key="sa_session", path="/")
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def api_auth_me(request: Request) -> dict:
    user = _current_user(request)
    return {
        "authenticated": bool(user),
        "user": user,
        "company_settings": get_company_settings(),
    }


@app.get("/api/admin/dashboard")
def api_admin_dashboard(request: Request) -> dict:
    user = _require_user(request)
    return {
        "user": user,
        "metrics": get_dashboard_metrics(),
        "company_settings": get_company_settings(),
        "audit_logs": list_audit_logs(40) if user["role"] == "admin" else [],
    }


@app.put("/api/admin/settings")
def api_update_settings(req: CompanySettingsUpdateRequest, request: Request) -> dict:
    admin = _require_admin(request)
    try:
        updated = update_company_settings(req.model_dump(exclude_none=True), actor=admin)
        return {"company_settings": updated}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/admin/logo")
async def api_upload_company_logo(request: Request, file: UploadFile = File(...)) -> dict:
    """Upload EPC company logo (PNG/JPG/WEBP) to embed on all generated client PDF proposals."""
    admin = _require_admin(request)
    raw = await file.read()
    if not raw or len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Logo dosyası boş veya 5 MB sınırını aşıyor.")
    try:
        import io
        from PIL import Image

        img = Image.open(io.BytesIO(raw)).convert("RGBA")
        img.thumbnail((600, 240))
        dest = OUTPUTS_DIR / "company_logo.png"
        img.save(dest, format="PNG")
        updated = set_company_logo(str(dest), actor=admin)
        return {
            "logo_url": f"/api/company-logo?t={int(time.time())}",
            "company_settings": updated,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Geçersiz görsel dosyası: {exc}") from exc


@app.delete("/api/admin/logo")
def api_delete_company_logo(request: Request) -> dict:
    admin = _require_admin(request)
    dest = OUTPUTS_DIR / "company_logo.png"
    if dest.is_file():
        dest.unlink()
    updated = set_company_logo("", actor=admin)
    return {"company_settings": updated}


@app.get("/api/company-logo")
def api_get_company_logo() -> FileResponse:
    cfg = get_company_settings()
    lp = (cfg.get("logo_path") or "").strip()
    if not lp or not Path(lp).is_file():
        raise HTTPException(status_code=404, detail="Kurumsal logo yüklenmemiş.")
    return FileResponse(path=lp, media_type="image/png")


@app.get("/api/admin/users")
def api_list_users(request: Request) -> dict:
    _require_admin(request)
    return {"items": list_users()}


@app.post("/api/admin/users")
def api_create_user(req: UserCreateRequest, request: Request) -> dict:
    admin = _require_admin(request)
    try:
        created = create_user(
            email=req.email,
            full_name=req.full_name,
            password=req.password,
            role=req.role,
            title=req.title,
            actor=admin,
        )
        return {"user": created}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/admin/users/{user_id}")
def api_patch_user(user_id: int, req: UserUpdateRequest, request: Request) -> dict:
    admin = _require_admin(request)
    try:
        updated = update_user_account(
            target_user_id=user_id,
            role=req.role,
            title=req.title,
            is_active=req.is_active,
            new_password=req.new_password,
            actor=admin,
        )
        return {"user": updated}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/admin/users/{user_id}")
def api_delete_user(user_id: int, request: Request) -> dict:
    admin = _require_admin(request)
    try:
        delete_user_account(target_user_id=user_id, actor=admin)
        return {"status": "deleted", "id": user_id}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/projects")
def api_list_projects(
    request: Request,
    status: str = Query(default=""),
    q: str = Query(default=""),
) -> dict:
    user = _require_user(request)
    return {
        "items": list_projects(user, status_filter=status, search_q=q),
        "metrics": get_dashboard_metrics(),
    }


@app.get("/api/projects/{project_id}")
def api_get_project(project_id: int, request: Request) -> dict:
    _require_user(request)
    proj = get_project_by_id(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Proje bulunamadı.")
    return {"project": proj}


@app.post("/api/projects")
def api_create_project(req: ProjectSaveRequest, request: Request) -> dict:
    user = _require_user(request)
    try:
        saved = save_project(req.model_dump(), actor=user, project_id=None)
        return {"project": saved}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/projects/{project_id}")
def api_replace_project(project_id: int, req: ProjectSaveRequest, request: Request) -> dict:
    user = _require_user(request)
    try:
        saved = save_project(req.model_dump(), actor=user, project_id=project_id)
        return {"project": saved}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/projects/{project_id}")
def api_patch_project_meta(project_id: int, req: ProjectMetaPatchRequest, request: Request) -> dict:
    user = _require_user(request)
    try:
        updated = update_project_meta(
            project_id=project_id,
            status=req.status,
            discount_pct=req.discount_pct,
            notes=req.notes,
            title=req.title,
            actor=user,
        )
        return {"project": updated}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/projects/{project_id}")
def api_delete_project(project_id: int, request: Request) -> dict:
    user = _require_user(request)
    try:
        delete_project(project_id, actor=user)
        return {"status": "deleted", "id": project_id}
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/messages")
def api_get_project_messages(project_id: int, request: Request) -> dict:
    _require_user(request)
    proj = get_project_by_id(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Proje bulunamadı.")
    return {
        "project": proj,
        "items": list_project_messages(project_id),
    }


@app.post("/api/projects/{project_id}/messages")
def api_post_project_message(
    project_id: int,
    req: ProjectMessageCreateRequest,
    request: Request,
) -> dict:
    user = _require_user(request)
    try:
        return add_project_message(
            project_id=project_id,
            message=req.message,
            actor=user,
            decision=req.decision,
        )
    except ValueError as exc:
        code = 403 if "Yalnızca Sistem Yöneticisi" in str(exc) else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/api/chat")
def api_assistant_chat(req: AssistantChatRequest) -> dict:
    """Context-aware SolarAgent AI engineering & sales conversational assistant."""
    msg = (req.message or "").strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Mesaj boş olamaz.")
    return generate_assistant_reply(
        message=msg,
        history=req.history,
        page=req.page,
        project_context=req.project_context,
    )


@app.get("/api/geocode")
def api_geocode(q: str = Query(..., min_length=2)) -> dict:
    """Fuzzy Turkish address, street, OSB, village, or GPS search."""
    return {"results": geocode_turkish_query(q, limit=6)}


# ── Official TKGM Cascading & Parcel Endpoints ───────────────────────────────

@app.get("/api/tkgm/iller")
def api_tkgm_iller() -> dict:
    try:
        return {"items": tkgm_list_provinces()}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"TKGM il listesi alınamadı: {exc}") from exc


@app.get("/api/tkgm/ilceler/{il_id}")
def api_tkgm_ilceler(il_id: int) -> dict:
    try:
        return {"items": tkgm_list_districts(il_id)}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"TKGM ilçe listesi alınamadı: {exc}") from exc


@app.get("/api/tkgm/mahalleler/{ilce_id}")
def api_tkgm_mahalleler(ilce_id: int) -> dict:
    try:
        return {"items": tkgm_list_mahalleler(ilce_id)}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"TKGM mahalle listesi alınamadı: {exc}") from exc


@app.get("/api/tkgm/by-coord")
def api_tkgm_by_coord(lat: float = Query(...), lon: float = Query(...)) -> dict:
    """Click-to-parcel: fetch exact official TKGM parcel polygon containing (lat, lon)."""
    try:
        return tkgm_get_parcel_by_coord(lat, lon)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"TKGM koordinat sorgusu başarısız: {exc}") from exc


@app.post("/api/lookup-parcel")
def api_lookup_parcel(req: ParcelLookupRequest) -> dict:
    """Fetch 100% real irregular TKGM parcel polygon & deed area (m² / dönüm) by Ada/Parsel."""
    try:
        if req.mahalle_id:
            return tkgm_get_parcel_by_id(req.mahalle_id, req.ada, req.parsel)
        return lookup_tkgm_by_names(req.il, req.ilce, req.mahalle, req.ada, req.parsel)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"TKGM parsel sorgusu başarısız: {exc}") from exc


@app.post("/api/parse-parcel")
async def api_parse_parcel(file: UploadFile = File(...)) -> dict:
    """Parse uploaded TKGM .pdf, .geojson/.json, or .kml parcel file & fetch real boundary."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Boş parsel dosyası.")
    try:
        return parse_parcel_file(content, file.filename or "parcel.pdf")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Parsel dosyası okunamadı: {exc}") from exc


@app.post("/api/parse-bill")
async def api_parse_bill(file: UploadFile = File(...)) -> dict:
    """Save uploaded bill image/PDF, generate preview, and parse via Vision/PDF reader."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Boş fatura dosyası.")
    suffix = Path(file.filename or "fatura.png").suffix.lower() or ".png"
    tmp_path = Path(tempfile.gettempdir()) / f"solaragent_bill_{int(time.time() * 1000)}{suffix}"
    tmp_path.write_bytes(content)
    bill_data = parse_bill(str(tmp_path))

    preview_data_url: Optional[str] = None
    if suffix == ".pdf":
        try:
            import pymupdf

            doc = pymupdf.open(stream=content, filetype="pdf")
            pix = doc[0].get_pixmap(dpi=130)
            b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
            preview_data_url = f"data:image/png;base64,{b64}"
        except Exception:
            preview_data_url = None

    return {
        "uploaded_bill_path": str(tmp_path),
        "bill_data": bill_data.model_dump(),
        "preview_data_url": preview_data_url,
    }


@app.post("/api/analyze")
def api_analyze(req: AnalyzeRequest, request: Request) -> dict:
    """Run full LangGraph SolarAgent pipeline for Rooftop or Land Parcel GES."""
    t0 = time.perf_counter()
    user = _current_user(request)
    settings = get_company_settings()

    # Enforce RBAC pricing policy when logged in as a Sales representative
    custom_capex = req.custom_capex_usd_per_kwp
    discount_pct = max(0.0, min(40.0, float(req.discount_pct or 0.0)))
    if user and user["role"] == "sales":
        custom_capex = None  # Sales uses official Admin scale-tier pricing
        max_disc = float(settings.get("sales_max_discount_pct", 8.0))
        if discount_pct > max_disc:
            raise HTTPException(
                status_code=400,
                detail=f"Satış yetkisiyle en fazla %{max_disc:g} indirim uygulanabilir.",
            )

    proj_meta = None
    if req.latlon_outer and len(req.latlon_outer) >= 3:
        proj = project_site_polygons(req.latlon_outer, req.latlon_obstacles, req.latlon_extra)
        proj_meta = proj
        poly_coords = proj["polygon_coords"]
        extra_coords = proj["extra_polygons"]
        obs_coords = proj["obstacle_polygons"]
        lat = proj["latitude"]
        lon = proj["longitude"]
    elif req.polygon_coords and len(req.polygon_coords) >= 3:
        poly_coords = req.polygon_coords
        extra_coords = req.extra_polygons
        obs_coords = req.obstacle_polygons
        lat = req.latitude
        lon = req.longitude
    else:
        raise HTTPException(status_code=400, detail="En az 3 köşeli çatı veya parsel poligonu gereklidir.")

    roof_input = RoofInput(
        installation_type=req.installation_type,
        polygon_coords=poly_coords,
        extra_polygons=extra_coords,
        merge_parcels=req.merge_parcels,
        obstacle_polygons=obs_coords,
        latitude=lat,
        longitude=lon,
        tilt_deg=req.tilt_deg,
        azimuth_deg=req.azimuth_deg,
        align_to_roof_edge=req.align_to_roof_edge,
        roof_type=req.roof_type,
        roof_pitch_deg=req.roof_pitch_deg,
        gable_use_both_sides=req.gable_use_both_sides,
        obstacle_margin_ratio=req.obstacle_margin_ratio,
        land_setback_m=req.land_setback_m,
        panel_watt_p=req.panel_watt_p,
        panel_width_m=req.panel_width_m if req.panel_width_m else 1.134,
        panel_height_m=req.panel_height_m if req.panel_height_m else 2.278,
        row_spacing_m=req.row_spacing_m,
        col_spacing_m=req.col_spacing_m,
        table_layout=req.table_layout,
        land_row_gap_m=req.land_row_gap_m,
        service_gap_every=req.service_gap_every,
        service_gap_m=req.service_gap_m,
        company_name=req.company_name or settings.get("company_name", "SolarAgent Mühendislik A.Ş."),
        custom_capex_usd_per_kwp=custom_capex,
        extra_capex_usd=req.extra_capex_usd,
        discount_pct=discount_pct,
        target_dc_ac_ratio=req.target_dc_ac_ratio,
        mv_voltage_kv=req.mv_voltage_kv,
        transformer_type=req.transformer_type,
        enh_distance_m=req.enh_distance_m,
    )

    bill_path = req.uploaded_bill_path
    if not bill_path and req.bill_preset_id:
        bill_path = BILL_PRESET_MAP.get(req.bill_preset_id)

    state = run_solar_pipeline(
        bill_file_path=bill_path,
        roof_input=roof_input,
        output_dir=str(OUTPUTS_DIR),
        bill_override=req.bill_override,
    )
    elapsed_sec = round(time.perf_counter() - t0, 3)

    geom = state["geometry_result"]
    solar = state["solar_data"]
    fin = state["financial_result"]
    bill = state["bill_data"]

    # Fetch real Copernicus DEM elevation grid & slope/aspect analysis for 3D terrain
    if proj_meta and req.installation_type == "land_parcel":
        terrain = fetch_site_terrain(
            outer_polygons_m=geom.outer_polygons or [poly_coords],
            min_lat=proj_meta["min_lat"],
            min_lon=proj_meta["min_lon"],
            m_per_deg_lat=proj_meta["m_per_deg_lat"],
            m_per_deg_lon=proj_meta["m_per_deg_lon"],
            grid_n=8,
        )
    else:
        terrain = TerrainData()

    monthly_production_kwh = [round(v * geom.system_kwp, 1) for v in solar.monthly_kwh_per_kwp]
    # 25-year cumulative net cashflow with realistic 0.5%/year module degradation
    cashflow_25y: list[float] = [round(-fin.capex_tl, 0)]
    cum_tl = -fin.capex_tl
    for yr in range(1, 26):
        cum_tl += fin.annual_savings_tl * (0.995 ** (yr - 1))
        cashflow_25y.append(round(cum_tl, 0))

    return {
        "elapsed_sec": elapsed_sec,
        "roof_coords_m": poly_coords,
        "outer_polygons_m": geom.outer_polygons,
        "tilt_deg": req.tilt_deg,
        "bill_data": bill.model_dump(),
        "solar_data": solar.model_dump(),
        "terrain_data": terrain.model_dump(),
        "geometry_result": geom.model_dump(),
        "financial_result": fin.model_dump(),
        "monthly_production_kwh": monthly_production_kwh,
        "cashflow_25y": cashflow_25y,
        "executive_summary": state["executive_summary"],
        "logs": state.get("logs", []),
        "downloads": {
            "dxf_url": f"/api/download/dxf?t={int(time.time())}",
            "pdf_url": f"/api/download/pdf?t={int(time.time())}",
        },
    }


@app.get("/api/download/dxf")
def download_dxf() -> FileResponse:
    dxf_file = OUTPUTS_DIR / "solar_roof_layout.dxf"
    if not dxf_file.is_file():
        raise HTTPException(status_code=404, detail="DXF dosyası henüz oluşturulmadı.")
    return FileResponse(
        path=str(dxf_file),
        media_type="application/dxf",
        filename="solaragent_ges_yerlesim.dxf",
    )


@app.get("/api/download/pdf")
def download_pdf() -> FileResponse:
    pdf_file = OUTPUTS_DIR / "solar_proposal.pdf"
    if not pdf_file.is_file():
        raise HTTPException(status_code=404, detail="PDF dosyası henüz oluşturulmadı.")
    return FileResponse(
        path=str(pdf_file),
        media_type="application/pdf",
        filename="solaragent_ges_teklif_raporu.pdf",
    )


if ASSETS_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")

if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
