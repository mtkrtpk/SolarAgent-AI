"""Free Copernicus DEM satellite elevation & terrain slope/aspect analysis via Open-Meteo."""

from __future__ import annotations

import math
from typing import Any

import requests

from agents.state import TerrainData

OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"


def _aspect_label_tr(grad_x: float, grad_y: float, slope_pct: float) -> str:
    """Return Turkish aspect label (which compass direction the terrain faces downhill)."""
    if slope_pct < 1.8:
        return "Düz Arazi (<%2 Eğim)"
    # Downhill vector is (-grad_x, -grad_y) where +x=East, +y=North
    dx, dy = -grad_x, -grad_y
    angle = math.degrees(math.atan2(dx, dy))  # 0=North, 90=East, 180=South, -90=West
    angle = (angle + 360.0) % 360.0
    if angle < 22.5 or angle >= 337.5:
        return "Kuzey Yamacı"
    if angle < 67.5:
        return "Kuzey-Doğu Yamacı"
    if angle < 112.5:
        return "Doğu Yamacı"
    if angle < 157.5:
        return "Güney-Doğu Yamacı"
    if angle < 202.5:
        return "Güney Yamacı"
    if angle < 247.5:
        return "Güney-Batı Yamacı"
    if angle < 292.5:
        return "Batı Yamacı"
    return "Kuzey-Batı Yamacı"


def _suitability_note_tr(avg_slope: float, max_slope: float, aspect: str) -> str:
    is_north = "Kuzey" in aspect
    if avg_slope < 4.5 and max_slope < 9.0:
        return "İdeal Düzlük — Standart çakma kazık konstrüksiyon için uygun"
    if avg_slope <= 10.0 and not is_north:
        return "Uygun Eğimli Saha — Güney/yan bakı üretim avantajı sağlar"
    if avg_slope <= 10.0 and is_north:
        return "Kuzey Yamacı — Kış gölgeleme riski için sıra arası artırılmalı"
    if avg_slope <= 15.0:
        return "Dik Eğim (%10–15) — Uzun kazık / kademeli masa veya tesviye gerekir"
    return "Zorlu Topoğrafya (>%15) — Hafriyat (grading) ve özel zemin etüdü önerilir"


def _synthetic_fallback_grid(
    lat_center: float,
    lon_center: float,
    xs: list[float],
    ys: list[float],
) -> list[list[float]]:
    """Deterministic gentle rolling terrain fallback when offline/sandboxed."""
    # Approximate Anatolian plateau elevation by coordinates
    base_alt = 980.0 if 31.0 <= lon_center <= 36.0 and lat_center < 40.0 else (
        680.0 if lon_center > 38.0 else 180.0
    )
    span_x = max(1.0, xs[-1] - xs[0])
    span_y = max(1.0, ys[-1] - ys[0])
    # Gentle ~3.5% south-facing slope + subtle natural undulation
    grid: list[list[float]] = []
    for y in ys:
        row: list[float] = []
        ny = (y - ys[0]) / span_y
        for x in xs:
            nx = (x - xs[0]) / span_x
            h = (
                base_alt
                + ny * (span_y * 0.032)
                + nx * (span_x * 0.012)
                + 1.4 * math.sin(nx * math.pi * 1.4) * math.cos(ny * math.pi * 1.2)
            )
            row.append(round(h, 2))
        grid.append(row)
    return grid


def fetch_site_terrain(
    outer_polygons_m: list[list[tuple[float, float]]],
    min_lat: float,
    min_lon: float,
    m_per_deg_lat: float,
    m_per_deg_lon: float,
    grid_n: int = 8,
) -> TerrainData:
    """Sample an N×N satellite elevation grid (Copernicus DEM) across the parcel and compute slope/aspect."""
    all_pts = [p for poly in outer_polygons_m for p in poly]
    if not all_pts:
        return TerrainData()

    x_min = min(p[0] for p in all_pts)
    x_max = max(p[0] for p in all_pts)
    y_min = min(p[1] for p in all_pts)
    y_max = max(p[1] for p in all_pts)

    pad_x = max(6.0, (x_max - x_min) * 0.08)
    pad_y = max(6.0, (y_max - y_min) * 0.08)
    gx_min, gx_max = round(x_min - pad_x, 2), round(x_max + pad_x, 2)
    gy_min, gy_max = round(y_min - pad_y, 2), round(y_max + pad_y, 2)

    nx = max(4, min(10, grid_n))
    ny = nx
    xs = [gx_min + (gx_max - gx_min) * i / (nx - 1) for i in range(nx)]
    ys = [gy_min + (gy_max - gy_min) * j / (ny - 1) for j in range(ny)]

    # Build flat lat/lon query list (max 100 pts per Open-Meteo request; 8x8 = 64 pts)
    q_lats: list[str] = []
    q_lons: list[str] = []
    for y in ys:
        lat = min_lat + (y / m_per_deg_lat)
        for x in xs:
            lon = min_lon + (x / m_per_deg_lon)
            q_lats.append(f"{lat:.6f}")
            q_lons.append(f"{lon:.6f}")

    elev_grid: list[list[float]] | None = None
    source: str = "demo_fallback"

    try:
        resp = requests.get(
            OPEN_METEO_ELEVATION_URL,
            params={"latitude": ",".join(q_lats), "longitude": ",".join(q_lons)},
            timeout=6,
        )
        if resp.status_code == 200:
            payload = resp.json()
            raw_elevs = payload.get("elevation")
            if isinstance(raw_elevs, list) and len(raw_elevs) == nx * ny:
                elev_grid = []
                for j in range(ny):
                    row = [round(float(raw_elevs[j * nx + i]), 2) for i in range(nx)]
                    elev_grid.append(row)
                source = "open_meteo_dem"
    except Exception:
        elev_grid = None

    if elev_grid is None:
        lat_c = min_lat + ((gy_min + gy_max) / 2.0) / m_per_deg_lat
        lon_c = min_lon + ((gx_min + gx_max) / 2.0) / m_per_deg_lon
        elev_grid = _synthetic_fallback_grid(lat_c, lon_c, xs, ys)
        source = "demo_fallback"

    flat_z = [z for row in elev_grid for z in row]
    min_z = min(flat_z)
    max_z = max(flat_z)
    mean_z = sum(flat_z) / len(flat_z)
    elev_diff = round(max_z - min_z, 2)

    # Fit least-squares plane z = a*x + b*y + c to get dominant site slope & aspect
    mx = sum(xs) / nx
    my = sum(ys) / ny
    sxx = sum((x - mx) ** 2 for x in xs) * ny or 1.0
    syy = sum((y - my) ** 2 for y in ys) * nx or 1.0
    sxz = 0.0
    syz = 0.0
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            dz = elev_grid[j][i] - mean_z
            sxz += (x - mx) * dz
            syz += (y - my) * dz
    grad_x = sxz / sxx
    grad_y = syz / syy
    avg_slope_pct = round(math.hypot(grad_x, grad_y) * 100.0, 2)

    # Local max slope across neighboring DEM cells
    dx_cell = max(1.0, (gx_max - gx_min) / (nx - 1))
    dy_cell = max(1.0, (gy_max - gy_min) / (ny - 1))
    max_slope_pct = avg_slope_pct
    for j in range(ny - 1):
        for i in range(nx - 1):
            gx_loc = (elev_grid[j][i + 1] - elev_grid[j][i]) / dx_cell
            gy_loc = (elev_grid[j + 1][i] - elev_grid[j][i]) / dy_cell
            loc_pct = math.hypot(gx_loc, gy_loc) * 100.0
            if loc_pct > max_slope_pct:
                max_slope_pct = loc_pct
    max_slope_pct = round(min(60.0, max_slope_pct), 2)

    aspect = _aspect_label_tr(grad_x, grad_y, avg_slope_pct)
    suitability = _suitability_note_tr(avg_slope_pct, max_slope_pct, aspect)
    rel_grid = [[round(z - min_z, 2) for z in row] for row in elev_grid]

    return TerrainData(
        min_elevation_m=round(min_z, 1),
        max_elevation_m=round(max_z, 1),
        elevation_diff_m=elev_diff,
        avg_slope_percent=avg_slope_pct,
        max_slope_percent=max_slope_pct,
        aspect_label=aspect,
        suitability_note=suitability,
        grid_nx=nx,
        grid_ny=ny,
        grid_x_min=gx_min,
        grid_x_max=gx_max,
        grid_y_min=gy_min,
        grid_y_max=gy_max,
        elevations_rel_m=rel_grid,
        source=source,
    )
