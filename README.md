# ☀️ SolarAgent AI v4.0 — Multi-Agent 3D Solar EPC, Live TKGM, AutoCAD & B2B SaaS Platform

**SolarAgent AI** is an autonomous multi-agent Solar EPC (GES) pre-feasibility, 3D Digital Twin, live TKGM Cadastral parcel, AutoCAD (`.dxf`), Single-Line Diagram (`.svg`), and B2B CRM quotation platform that compresses a **3–5 day** manual engineering workflow into **under 2 seconds**.

---

## 🚀 Key Capabilities

1. **Live 81-Province TKGM Cadastral & Multi-Parcel Merging (`agents/parcel_utils.py`):**
   - Cascading *İl → İlçe → Mahalle → Ada → Parsel* live TKGM MEGSIS v3.1 lookup, 1-click satellite parcel picker, multi-parcel *Tevhid* union (`87+88`), and table-aware **TKGM PDF / GeoJSON / KML** parser (`PyMuPDF`).
   - Multi-source Turkish geocoding (ArcGIS + Photon OSM + offline fallback).

2. **Hybrid Agentic AI + 100% Deterministic Engineering (`LangGraph` Supervisor-Worker):**
   - **BillParser Agent (`bill_parser.py`):** Multimodal Vision LLM (`Gemini 2.5 Flash` / `GPT-4o`) + deterministic e-Fatura PDF reader.
   - **SolarAPI Agent (`solar_api.py`):** Live EU JRC **PVGIS v5.2** satellite irradiation (`kWh/m²`), ambient thermal efficiency loss (`l_tg %`), and astronomical summer/equinox/winter sun elevation angles.
   - **Terrain DEM Service (`terrain_api.py`):** Copernicus satellite DEM elevation grid (`8×8`), average/max `%` slope, compass aspect (*Güney/Kuzey Yamacı*), and construction suitability classification.
   - **GeometryCAD Agent (`geometry_cad.py`):** Deterministic `Shapely` + `ezdxf` R2010 engine up to **25,000 panels (~13.75 MWp)**:
     - **Rooftop GES:** Flat, Pitched Triangular Gable (*Beşik Çatı* with ridge clearance & single/dual slope control), and Single-Slope Shed (*Tek Eğimli*) 3D modeling + obstacle avoidance.
     - **Ground-Mount Land GES:** 5m zoning setback, automatic `Optimum (AUTO)` selection across `2P / 2L / 1P` steel tables, orphan stub filtering (`min_table_cols`), latitude-exact Dec 21 winter shading corridors, **Step-Up Transformer Kiosk (100–2500 kVA, 34.5/0.4 kV)** with northern winter shadow exclusion, String Inverter stations, strictly interior AC collector cable trenches, Bill of Materials (**BoM**), and layered **AutoCAD `.dxf`**.
   - **Financial Agent (`financial.py`):** Scale-tiered turnkey `$/kWp` pricing, commercial discount policy, 25-year net cashflow, carbon offset, and vector-CAD-embedded client proposal **`.pdf`** (`ReportLab`).

3. **3-Surface WebGL & SaaS Frontend (`web/`):**
   - **Corporate Landing Page (`/`):** Architectural hero slider, quick-launch discovery dock, and interactive **3D Exploded-View 550W Solar Panel Anatomy** (`panel3d.js`).
   - **3D Engineering & TKGM Studio (`/studio.html`):** Real-time `Three.js` 3D Digital Twin (sculpted DEM hills, 3D gable roofs, 3D concrete transformer kiosk, inverters, cables & sun-path shadows), Google Hybrid/Esri zoom-22 GIS map, 2D AutoCAD vector canvas, IEC 60617 **Single-Line Diagram (`SLD .svg`)**, and BoM table.
   - **Corporate B2B Admin & CRM Portal (`/admin.html`):** SQLite + `PBKDF2-HMAC-SHA256` authentication (`agents/auth_db.py`), strict **Admin / Engineer / Sales** RBAC, **Project Internal Messaging & Admin-Only Final Approval Workflow (`💬 Mesaj & Onay`)**, White-Label PDF logo upload, live `USD/TRY` & `$/kWp` pricing management, project archive (`3D Aç →` deep-link restore), Excel/CSV export, and audit trail.
   - **Context-Aware AI Engineering & Sales Assistant (`agents/assistant_bot.py`, `web/chatbot.js`):** Floating conversational assistant across all pages that reads the active plant's verified kWp, transformer, PVGIS, and ROI numbers without hallucination (live Gemini/GPT + deterministic offline expert engine).

---

## 🛠️ Quick Start

```bash
# 1. Create virtual environment & install dependencies
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

# 2. (Optional) Configure Gemini or OpenAI API key for live Vision bill parsing
cp .env.example .env

# 3. Launch the Web Platform (opens http://127.0.0.1:8000)
.venv/bin/python run_web.py
```

*(On macOS, you can also double-click **`SolarAgent_Baslat.command`** in Finder to launch the server and browser in one click.)*

### Default Corporate Demo Accounts (`/admin.html`)
- **Admin:** `admin@solaragent.ai` / `Admin2026!`
- **Engineer:** `muhendis@solaragent.ai` / `Muhendis2026!`
- **Sales Rep:** `satis@solaragent.ai` / `Satis2026!`

---

## 🧪 Automated Verification & Multi-Agent Benchmark

```bash
# Run 5-scenario multi-agent accuracy & latency benchmark
.venv/bin/python tests/run_benchmark.py

# Run end-to-end B2B SaaS security, PBKDF2, RBAC & CRM persistence tests
.venv/bin/python tests/test_saas_paket3.py
```

---

## 📁 Project Structure

```text
solar_agent_project/
├── api.py                        # FastAPI v4.0 server (3D/CAD, Live TKGM, Auth, RBAC & CRM)
├── run_web.py                    # Single-command launcher (http://127.0.0.1:8000)
├── SolarAgent_Baslat.command     # Double-clickable macOS launcher
├── web/
│   ├── index.html / landing.*    # Corporate landing page & KVKK modals
│   ├── panel3d.js                # 3D exploded 7-layer 550W PV module inspector
│   ├── studio.html / studio.css  # Full-screen 3D Digital Twin, GIS, CAD & SLD workbench
│   ├── scene3d.js                # Three.js 3D terrain, gable roof, transformer & sun engine
│   ├── app.js                    # Studio controller, multi-parcel TKGM, SLD SVG & CRM sync
│   ├── chatbot.js                # Context-aware floating AI engineering & sales assistant
│   └── admin.html / admin.*      # Corporate Admin, Approval Chat, Sales CRM & RBAC portal
├── agents/
│   ├── state.py                  # Pydantic v2 schemas & LangGraph SolarAgentState
│   ├── supervisor.py             # LangGraph Supervisor-Worker StateGraph
│   ├── assistant_bot.py          # Context-aware conversational AI assistant (LLM + deterministic)
│   ├── auth_db.py                # SQLite persistence, PBKDF2 auth, RBAC, approval chat & CRM
│   ├── parcel_utils.py           # Live TKGM MEGSIS v3.1 client, PDF parser & WGS84 meter proj
│   ├── terrain_api.py            # Copernicus DEM satellite elevation, slope % & aspect
│   ├── bill_parser.py            # Vision LLM + deterministic e-Fatura PDF reader
│   ├── solar_api.py              # EU PVGIS v5.2 REST client + astronomical solar angles
│   ├── geometry_cad.py           # Shapely layout, transformer/inverter/cable CAD & .dxf
│   └── financial.py              # Live scale-tiered CAPEX, 25Y ROI & ReportLab .pdf
├── assets/                       # Sample industrial bills, TKGM parcels & architecture diagram
├── final_deliverables/           # Final SE423 & IE344 reports (.pdf/.docx), slides & script
├── docs/
│   ├── midterm/                  # Archived midterm proposals (SE423 & IE344)
│   └── archive/                  # Course template & planning docs
└── tests/
    ├── run_benchmark.py          # 5-scenario multi-agent evaluation suite
    └── test_saas_paket3.py       # 8-suite RBAC, approval chat, AI bot & CRM integration tests
```

---

**Author:** Muhammed Taha Karatopak
