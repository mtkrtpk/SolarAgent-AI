"""Deterministic roof/land geometry, obstacle avoidance, inverter sizing, and DXF export."""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

import ezdxf
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points, unary_union
from shapely.prepared import prep

from agents.state import PANEL_SPECS, GeometryResult, RoofInput

_INVERTER_TIERS_KW = [125, 100, 60, 50, 30, 20, 10, 5]
_TRANSFORMER_TIERS_KVA = [100, 160, 250, 400, 630, 800, 1000, 1250, 1600, 2000, 2500]


def _shrink_polygon_to_margin(roof_poly: Polygon, margin_ratio: float) -> Polygon:
    """Inset polygon via binary search so usable area equals (1 - margin_ratio) * gross."""
    if margin_ratio <= 0.0:
        return roof_poly

    target_area = roof_poly.area * (1.0 - margin_ratio)
    minx, miny, maxx, maxy = roof_poly.bounds
    max_inset = min(maxx - minx, maxy - miny) / 2.0

    low, high = 0.0, max_inset
    best_poly = roof_poly
    for _ in range(32):
        mid = (low + high) / 2.0
        candidate = roof_poly.buffer(-mid, join_style="mitre")
        if candidate.is_empty or candidate.area <= 0:
            high = mid
            continue
        if candidate.geom_type == "MultiPolygon":
            candidate = max(candidate.geoms, key=lambda g: g.area)
        best_poly = candidate
        if candidate.area > target_area:
            low = mid
        else:
            high = mid

    return best_poly


def _inset_land_parcel(parcel_poly: Polygon, setback_m: float) -> Polygon:
    """Apply fixed zoning setback (meters) for ground-mounted land parcels."""
    candidate = parcel_poly.buffer(-setback_m, join_style="mitre")
    if candidate.is_empty or candidate.area <= 0:
        return _shrink_polygon_to_margin(parcel_poly, 0.15)
    if candidate.geom_type == "MultiPolygon":
        return max(candidate.geoms, key=lambda g: g.area)
    return candidate


def _longest_edge_angle_deg(coords: list[tuple[float, float]]) -> float:
    """Return angle in degrees of the longest polygon edge, normalized to [-90, 90)."""
    best_len = -1.0
    best_angle = 0.0
    n = len(coords)
    for i in range(n):
        x1, y1 = coords[i]
        x2, y2 = coords[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        edge_len = math.hypot(dx, dy)
        if edge_len > best_len:
            best_len = edge_len
            angle = math.degrees(math.atan2(dy, dx))
            while angle >= 90.0:
                angle -= 180.0
            while angle < -90.0:
                angle += 180.0
            best_angle = angle
    return round(best_angle, 2)


def _grid_place_rooftop(
    usable_geom,
    panel_w: float,
    panel_h: float,
    col_gap: float,
    row_gap: float,
) -> list[Polygon]:
    """Place non-overlapping rectangular panels inside usable_geom."""
    if usable_geom.is_empty:
        return []
    minx, miny, maxx, maxy = usable_geom.bounds
    step_x = panel_w + col_gap
    step_y = panel_h + row_gap
    prepared = prep(usable_geom)

    placed: list[Polygon] = []
    max_panels = 25000
    y = miny
    while y + panel_h <= maxy + 1e-6 and len(placed) < max_panels:
        band = usable_geom.intersection(box(minx - 1.0, y, maxx + 1.0, y + panel_h))
        if not band.is_empty:
            b_minx, _, b_maxx, _ = band.bounds
            start_idx = max(0, int(math.floor((b_minx - minx) / step_x)))
            x = minx + start_idx * step_x
            while x + panel_w <= b_maxx + 1e-6 and len(placed) < max_panels:
                candidate = box(x, y, x + panel_w, y + panel_h)
                if prepared.covers(candidate):
                    placed.append(candidate)
                x += step_x
        y += step_y
    return placed


def _grid_place_land_2p(
    usable_geom,
    panel_w: float,
    panel_h: float,
    tilt_deg: float,
    col_gap: float,
    latitude: float = 37.87,
    table_layout: str = "2P",
    manual_row_gap_m: float | None = None,
    service_gap_every: int = 20,
    service_gap_m: float = 1.50,
) -> tuple[list[Polygon], float]:
    """Place 1P/2P/2L ground-mount steel tables facing South with auto or manual row corridor."""
    if usable_geom.is_empty:
        return [], 0.0

    # Resolve module orientation & stacked rows inside each steel table
    layout_key = (table_layout or "2P").upper()
    if layout_key == "1P":
        pw, ph, rows_in_table = panel_w, panel_h, 1
    elif layout_key == "2L":
        pw, ph, rows_in_table = panel_h, panel_w, 2
    else:
        pw, ph, rows_in_table = panel_w, panel_h, 2

    minx, miny, maxx, maxy = usable_geom.bounds
    tilt_rad = math.radians(max(10.0, min(45.0, tilt_deg)))
    proj_h = ph * math.cos(tilt_rad)
    mid_gap = 0.04 if rows_in_table > 1 else 0.0
    table_depth = rows_in_table * proj_h + mid_gap * (rows_in_table - 1)

    if manual_row_gap_m is not None and manual_row_gap_m > 0:
        inter_row_corridor = round(float(manual_row_gap_m), 2)
    else:
        # Winter solstice (Dec 21, 10:00-14:00 window) solar elevation at site latitude
        winter_noon_deg = max(12.0, 90.0 - abs(latitude) - 23.44)
        winter_design_elev_rad = math.radians(max(10.0, winter_noon_deg * 0.85))
        table_vertical_rise = rows_in_table * ph * math.sin(tilt_rad)
        inter_row_corridor = max(1.8, min(9.0, round(table_vertical_rise / math.tan(winter_design_elev_rad), 2)))

    pitch_y = table_depth + inter_row_corridor
    prepared = prep(usable_geom)
    # Real EPC rule: never build 1-3 column orphan steel stubs (minimum half-table = 4 columns)
    min_table_cols = 4 if usable_geom.area > 1500.0 else 2

    def _run_with_y_offset(y_offset: float) -> list[Polygon]:
        res: list[Polygon] = []
        max_panels = 25000
        y = miny + y_offset
        while y + table_depth <= maxy + 1e-6 and len(res) < max_panels:
            band = usable_geom.intersection(box(minx - 1.0, y, maxx + 1.0, y + table_depth))
            if not band.is_empty:
                b_minx, _, b_maxx, _ = band.bounds
                x = b_minx
                current_run: list[Polygon] = []
                col_in_block = 0

                def _flush_run() -> None:
                    nonlocal current_run
                    cols_in_run = len(current_run) // rows_in_table
                    if cols_in_run >= min_table_cols:
                        res.extend(current_run)
                    current_run = []

                while x + pw <= b_maxx + 1e-6 and (len(res) + len(current_run)) < max_panels:
                    if rows_in_table == 1:
                        p_box = box(x, y, x + pw, y + proj_h)
                        if prepared.covers(p_box):
                            current_run.append(p_box)
                            col_in_block += 1
                        else:
                            _flush_run()
                            col_in_block = 0
                    else:
                        lower_panel = box(x, y, x + pw, y + proj_h)
                        upper_panel = box(x, y + proj_h + mid_gap, x + pw, y + table_depth)
                        if prepared.covers(lower_panel) and prepared.covers(upper_panel):
                            current_run.append(lower_panel)
                            current_run.append(upper_panel)
                            col_in_block += 1
                        else:
                            _flush_run()
                            col_in_block = 0

                    if col_in_block > 0 and col_in_block >= service_gap_every and service_gap_m > 0:
                        _flush_run()
                        x += pw + service_gap_m
                        col_in_block = 0
                    else:
                        x += pw + col_gap
                _flush_run()
            y += pitch_y
        return res

    # Optimize vertical row phase (4 candidate offsets) to hug sloped southern edges tightly
    best_placed: list[Polygon] = []
    for frac in (0.0, 0.25, 0.5, 0.75):
        cand = _run_with_y_offset(frac * pitch_y)
        if len(cand) > len(best_placed):
            best_placed = cand
    return best_placed, inter_row_corridor


def _size_inverters(
    system_kwp: float,
    panel_count: int,
    target_dc_ac: float = 1.18,
) -> tuple[float, float, str, int, int]:
    """Select commercial string inverters targeting user-configured DC/AC ratio."""
    if system_kwp <= 0 or panel_count <= 0:
        return 0.0, 1.0, "Yok", 0, 0

    ratio = max(1.00, min(1.35, float(target_dc_ac or 1.18)))
    target_ac = system_kwp / ratio
    remaining = target_ac
    chosen: list[int] = []

    for tier in _INVERTER_TIERS_KW:
        while remaining >= tier * 0.88:
            chosen.append(tier)
            remaining -= tier

    if not chosen or (remaining > 3.5 and sum(chosen) < system_kwp * 0.72):
        smallest = next((t for t in reversed(_INVERTER_TIERS_KW) if t >= remaining), 5)
        chosen.append(smallest)

    total_ac = float(sum(chosen))
    dc_ac = round(system_kwp / total_ac, 2) if total_ac > 0 else 1.0
    counts = Counter(chosen)
    parts = [f"{cnt}×{kw} kW" for kw, cnt in sorted(counts.items(), reverse=True)]
    summary = f"{' + '.join(parts)} ({total_ac:.0f} kW AC | DC/AC: {dc_ac:.2f})"
    strings = max(1, math.ceil(panel_count / 18))
    return total_ac, dc_ac, summary, strings, len(chosen)


def _size_transformer(
    inv_ac_kw: float,
    installation_type: str,
    mv_voltage_kv: float = 34.5,
    transformer_type: str = "auto",
    enh_distance_m: float = 0.0,
) -> dict:
    """Select TEDAŞ/EDAŞ standard step-up transformer kiosk(s), MV cells, AC currents & ENH cost."""
    mv_kv = float(mv_voltage_kv) if mv_voltage_kv in (15.8, 31.5, 34.5) else 34.5
    lv_current_a = round((inv_ac_kw * 1000.0) / (math.sqrt(3.0) * 400.0 * 0.95), 1) if inv_ac_kw > 0 else 0.0
    mv_current_a = round((inv_ac_kw * 1000.0) / (math.sqrt(3.0) * (mv_kv * 1000.0) * 0.95), 1) if inv_ac_kw > 0 else 0.0
    enh_m = max(0.0, float(enh_distance_m or 0.0))
    enh_est_usd = round((enh_m * 55.0) / 500.0) * 500.0 if enh_m > 0 else 0.0

    use_dry = (transformer_type == "dry_cast") or (transformer_type == "auto" and installation_type == "rooftop")
    type_label = "Kuru Tip (Cast Resin)" if use_dry else "Yağlı Tip Hermetik (ONAN)"

    if inv_ac_kw <= 0:
        return {
            "total_kva": 0, "count": 0, "summary": "Gerekmiyor", "est_usd": 0.0,
            "type_label": type_label, "mv_cells": "Yok",
            "lv_current_a": 0.0, "mv_current_a": 0.0, "mv_kv": mv_kv, "enh_usd": 0.0,
        }
    if inv_ac_kw <= 50 and installation_type == "rooftop":
        return {
            "total_kva": 0, "count": 0, "summary": "AG Direkt Bağlantı (≤50 kW, Trafo Gerekmez)",
            "est_usd": 0.0, "type_label": "AG Direkt (0.4 kV)", "mv_cells": "Gerekmiyor",
            "lv_current_a": lv_current_a, "mv_current_a": 0.0, "mv_kv": mv_kv, "enh_usd": 0.0,
        }

    # Design target: 1.15x AC power to cover cos(phi)=0.92 + 40°C summer derating
    required_kva = inv_ac_kw * 1.15
    if required_kva <= 2500:
        unit_kva = next((t for t in _TRANSFORMER_TIERS_KVA if t >= required_kva), 2500)
        count = 1
    else:
        count = max(2, math.ceil(required_kva / 2250.0))
        per_unit_req = required_kva / count
        unit_kva = next((t for t in _TRANSFORMER_TIERS_KVA if t >= per_unit_req), 2500)

    total_kva = unit_kva * count
    load_pct = min(99, round((inv_ac_kw / total_kva) * 100))

    if unit_kva <= 1000:
        mv_cells = f"{count * 3}× OG Hücre (Giriş + Çıkış + Sigortalı Yük Ayırıcı)"
    else:
        mv_cells = f"{count * 4}× OG Hücre (Giriş + Çıkış + Kesicili Ölçü + Koruma)"

    cost_per_kva = 42.0 if unit_kva >= 1250 else (52.0 if unit_kva >= 630 else 68.0)
    if use_dry:
        cost_per_kva *= 1.18
    est_usd = round((total_kva * cost_per_kva + count * 14000.0) / 500.0) * 500.0
    summary = f"{count}×{unit_kva:,} kVA {mv_kv:g}/0.4 kV {type_label} (%{load_pct} Yük)".replace(",", ".")

    return {
        "total_kva": total_kva,
        "count": count,
        "summary": summary,
        "est_usd": float(est_usd),
        "type_label": type_label,
        "mv_cells": mv_cells,
        "lv_current_a": lv_current_a,
        "mv_current_a": mv_current_a,
        "mv_kv": mv_kv,
        "enh_usd": float(enh_est_usd),
    }


def _walk_ring_exact(ring, d1: float, d2: float) -> list[tuple[float, float]]:
    """Return exact vertex-following polyline along the shorter arc of a LinearRing from d1 to d2."""
    length = ring.length
    if length <= 1e-6:
        return []
    coords = list(ring.coords)
    # Cumulative distances of each vertex along the ring
    cum = [0.0]
    for i in range(1, len(coords)):
        cum.append(cum[-1] + math.hypot(coords[i][0] - coords[i - 1][0], coords[i][1] - coords[i - 1][1]))

    p1 = ring.interpolate(d1)
    p2 = ring.interpolate(d2)
    fwd = (d2 - d1) % length
    bwd = (d1 - d2) % length

    pts: list[tuple[float, float]] = [(round(p1.x, 3), round(p1.y, 3))]
    if fwd <= bwd:
        if d2 >= d1:
            for d_v, c in zip(cum, coords):
                if d1 + 1e-3 < d_v < d2 - 1e-3:
                    pts.append((round(c[0], 3), round(c[1], 3)))
        else:
            for d_v, c in zip(cum, coords):
                if d_v > d1 + 1e-3:
                    pts.append((round(c[0], 3), round(c[1], 3)))
            for d_v, c in zip(cum, coords):
                if d_v < d2 - 1e-3:
                    pts.append((round(c[0], 3), round(c[1], 3)))
    else:
        if d1 >= d2:
            for d_v, c in zip(reversed(cum), reversed(coords)):
                if d2 + 1e-3 < d_v < d1 - 1e-3:
                    pts.append((round(c[0], 3), round(c[1], 3)))
        else:
            for d_v, c in zip(reversed(cum), reversed(coords)):
                if d_v < d1 - 1e-3:
                    pts.append((round(c[0], 3), round(c[1], 3)))
            for d_v, c in zip(reversed(cum), reversed(coords)):
                if d_v > d2 + 1e-3:
                    pts.append((round(c[0], 3), round(c[1], 3)))
    pts.append((round(p2.x, 3), round(p2.y, 3)))
    return pts


def _route_cable_inside_site(
    start_xy: tuple[float, float],
    end_xy: tuple[float, float],
    site_union,
    corridor_rings: list,
) -> list[tuple[float, float]]:
    """Route AC collector trench strictly inside parcel boundaries (direct L or exact inner service road)."""
    ix, iy = start_xy
    tx, ty = end_xy

    # 1. Try clean orthogonal L-routes and direct diagonal — accept only if 100% inside parcel
    candidates = [
        [(ix, iy), (tx, iy), (tx, ty)],
        [(ix, iy), (ix, ty), (tx, ty)],
        [(ix, iy), (tx, ty)],
    ]
    for path in candidates:
        if site_union.covers(LineString(path)):
            return [(round(x, 3), round(y, 3)) for x, y in path]

    # 2. Concave / multi-parcel notch: walk exact vertices of interior service-road ring (guaranteed inside!)
    p_start = Point(ix, iy)
    p_end = Point(tx, ty)
    for poly_part, ring in corridor_rings:
        if poly_part.buffer(0.5).covers(p_start) and poly_part.buffer(0.5).covers(p_end):
            d1 = ring.project(p_start)
            d2 = ring.project(p_end)
            arc = _walk_ring_exact(ring, d1, d2)
            if arc:
                pts = [(round(ix, 3), round(iy, 3)), *arc, (round(tx, 3), round(ty, 3))]
                if site_union.buffer(0.05).covers(LineString(pts)):
                    return pts

    # 3. Disconnected parcels (e.g. narrow rural road between 133/2 and 134/1):
    #    Stay inside parcel A -> cross at narrowest road bridge -> stay inside parcel B!
    start_part = next(((part, ring) for part, ring in corridor_rings if part.buffer(0.6).covers(p_start)), None)
    end_part = next(((part, ring) for part, ring in corridor_rings if part.buffer(0.6).covers(p_end)), None)
    if start_part and end_part and start_part[0] is not end_part[0]:
        pa, ring_a = start_part
        pb, ring_b = end_part
        ba, bb = nearest_points(pa, pb)
        arc_a = _walk_ring_exact(ring_a, ring_a.project(p_start), ring_a.project(ba))
        arc_b = _walk_ring_exact(ring_b, ring_b.project(bb), ring_b.project(p_end))
        return [(round(ix, 3), round(iy, 3)), *arc_a, *arc_b, (round(tx, 3), round(ty, 3))]

    return [(round(ix, 3), round(iy, 3)), (round(tx, 3), round(ty, 3))]


def _place_electrical_equipment(
    site_union,
    usable_geom,
    placed_polys: list[Polygon],
    transformer_count: int,
    inverter_unit_count: int,
    installation_type: str,
) -> tuple[list[list[tuple[float, float]]], list[tuple[float, float]], list[list[tuple[float, float]]], list[Polygon]]:
    """Place transformer kiosk(s) strictly INSIDE parcel boundary, inverters, & interior AC cables."""
    if site_union.is_empty or not placed_polys:
        return [], [], [], placed_polys

    minx, miny, maxx, maxy = site_union.bounds
    kiosk_w = 6.2 if installation_type == "land_parcel" else 4.2
    kiosk_h = 3.2 if installation_type == "land_parcel" else 2.6
    hw, hh = kiosk_w / 2.0, kiosk_h / 2.0
    safe_margin = math.hypot(hw, hh) + 1.0  # Guarantees full rectangle stays inside parcel fence

    tr_boxes: list[list[tuple[float, float]]] = []
    tr_centers: list[tuple[float, float]] = []
    tr_shapes: list[Polygon] = []

    if transformer_count > 0:
        if installation_type == "rooftop":
            # In Rooftop GES, the heavy step-up transformer kiosk sits on GROUND LEVEL beside the building wall,
            # NOT on top of the roof — so it never blocks or removes rooftop panels!
            outer_bnd = site_union.boundary
            c_site = site_union.centroid
            se_target = Point(maxx, miny)
            on_wall, _ = nearest_points(outer_bnd, se_target) if not outer_bnd.is_empty else (se_target, se_target)
            vx, vy = on_wall.x - c_site.x, on_wall.y - c_site.y
            norm = math.hypot(vx, vy) or 1.0
            ux, uy = vx / norm, vy / norm
            tx_perp, ty_perp = -uy, ux
            for idx in range(transformer_count):
                kx = round(on_wall.x + ux * (max(hw, hh) + 2.4) + tx_perp * idx * (kiosk_w + 2.0), 3)
                ky = round(on_wall.y + uy * (max(hw, hh) + 2.4) + ty_perp * idx * (kiosk_w + 2.0), 3)
                k_shape = box(kx - hw, ky - hh, kx + hw, ky + hh)
                tr_shapes.append(k_shape)
                tr_centers.append((kx, ky))
                tr_boxes.append([
                    (round(kx - hw, 3), round(ky - hh, 3)),
                    (round(kx + hw, 3), round(ky - hh, 3)),
                    (round(kx + hw, 3), round(ky + hh, 3)),
                    (round(kx - hw, 3), round(ky + hh, 3)),
                ])
        else:
            safe_zone = site_union.buffer(-safe_margin, join_style="mitre")
            if safe_zone.is_empty:
                safe_zone = site_union.buffer(-max(hw, hh), join_style="mitre")
            if safe_zone.is_empty:
                safe_zone = usable_geom if not usable_geom.is_empty else site_union

            # Prefer the largest polygon part for primary substation placement
            safe_parts = _extract_polygons(safe_zone)
            primary_safe = max(safe_parts, key=lambda g: g.area) if safe_parts else safe_zone

            s_minx, s_miny, s_maxx, s_maxy = primary_safe.bounds
            anchor_targets = [
                Point(s_maxx, s_miny),                 # South-East corner (preferred road access)
                Point(s_minx, s_miny),                 # South-West corner
                Point((s_minx + s_maxx) / 2.0, s_miny),
                Point(s_maxx, s_maxy),                 # North-East corner
                Point(s_minx, s_maxy),                 # North-West corner
            ]

            ring_bnd = primary_safe.exterior if primary_safe.geom_type == "Polygon" else primary_safe.boundary
            for idx in range(transformer_count):
                target = anchor_targets[idx % len(anchor_targets)]
                chosen_pt = None

                # Search along the safe interior perimeter near target for a non-overlapping spot 100% inside site
                if ring_bnd and not ring_bnd.is_empty:
                    on_safe, _ = nearest_points(ring_bnd, target)
                    d0 = ring_bnd.project(on_safe)
                    ring_len = ring_bnd.length or 1.0
                    for step_i in range(24):
                        d_try = (d0 + step_i * (kiosk_w + 3.0)) % ring_len
                        cand = ring_bnd.interpolate(d_try)
                        cand_box = box(cand.x - hw, cand.y - hh, cand.x + hw, cand.y + hh)
                        if site_union.covers(cand_box) and all(not cand_box.intersects(prev.buffer(2.0)) for prev in tr_shapes):
                            chosen_pt = cand
                            break

                if chosen_pt is None:
                    rp = primary_safe.representative_point()
                    chosen_pt = Point(rp.x + idx * (kiosk_w + 2.5), rp.y)

                kx, ky = round(chosen_pt.x, 3), round(chosen_pt.y, 3)
                k_shape = box(kx - hw, ky - hh, kx + hw, ky + hh)
                tr_shapes.append(k_shape)
                tr_centers.append((kx, ky))
                tr_boxes.append([
                    (round(kx - hw, 3), round(ky - hh, 3)),
                    (round(kx + hw, 3), round(ky - hh, 3)),
                    (round(kx + hw, 3), round(ky + hh, 3)),
                    (round(kx - hw, 3), round(ky + hh, 3)),
                ])

    # Remove any PV panels inside the transformer kiosk's asymmetric winter shading & safety zone (Land GES only)
    filtered_panels = placed_polys
    if tr_shapes and installation_type == "land_parcel":
        shadow_zones = []
        for s in tr_shapes:
            s_minx, s_miny, s_maxx, s_maxy = s.bounds
            shadow_zones.append(box(s_minx - 3.0, s_miny - 2.0, s_maxx + 3.0, s_maxy + 7.0))
        tr_exclusion = unary_union(shadow_zones)
        filtered_panels = [p for p in placed_polys if not p.intersects(tr_exclusion)] or placed_polys

        # Also clean up any tiny <4-panel orphan fragments left behind right next to the shadow cutout
        if installation_type == "land_parcel" and len(filtered_panels) > 40:
            by_row: dict[int, list[Polygon]] = {}
            for p in filtered_panels:
                rk = int(round(p.bounds[1] / 4.0))
                by_row.setdefault(rk, []).append(p)
            cleaned: list[Polygon] = []
            for row_polys in by_row.values():
                if len(row_polys) >= 4:
                    cleaned.extend(row_polys)
            if cleaned:
                filtered_panels = cleaned

    # Place inverter stations strictly inside parcel boundary near panel clusters
    inv_positions: list[tuple[float, float]] = []
    vis_inv_count = max(1, min(inverter_unit_count, 18))
    if filtered_panels:
        step = max(1, len(filtered_panels) // vis_inv_count)
        for i in range(vis_inv_count):
            p_idx = min(len(filtered_panels) - 1, i * step + step // 2)
            p_bounds = filtered_panels[p_idx].bounds
            cx_p = (p_bounds[0] + p_bounds[2]) / 2.0
            cy_p = (p_bounds[1] + p_bounds[3]) / 2.0
            cand_pt = Point(cx_p, p_bounds[1] - 0.85)
            if not site_union.buffer(-0.8).covers(cand_pt):
                cand_pt = Point(cx_p, cy_p)
            inv_positions.append((round(cand_pt.x, 3), round(cand_pt.y, 3)))

    # Precompute interior service-road corridor rings (shrink 1.5m; fall back to 0.5m if narrow neck splits)
    corridor_rings = []
    for part in _extract_polygons(site_union):
        chosen_ring = None
        for inset_d in (1.5, 0.8, 0.35):
            inner_parts = _extract_polygons(part.buffer(-inset_d, join_style="mitre"))
            if len(inner_parts) == 1:
                chosen_ring = inner_parts[0].exterior
                break
        if chosen_ring is None:
            chosen_ring = part.exterior
        corridor_rings.append((part, chosen_ring))

    # Route AC cables strictly inside the parcel to nearest transformer kiosk
    cable_routes: list[list[tuple[float, float]]] = []
    if tr_centers and inv_positions:
        for ix, iy in inv_positions:
            tx, ty = min(tr_centers, key=lambda tc: math.hypot(tc[0] - ix, tc[1] - iy))
            route = _route_cable_inside_site((ix, iy), (tx, ty), site_union, corridor_rings)
            cable_routes.append(route)

    return tr_boxes, inv_positions, cable_routes, filtered_panels


def _build_bom_summary(
    panel_count: int,
    panel_watt_p: int,
    system_kwp: float,
    inverter_summary: str,
    tr_info: dict,
    string_count: int,
    cable_routes: list[list[tuple[float, float]]],
    installation_type: str,
    enh_distance_m: float = 0.0,
) -> list[dict[str, str]]:
    """Build deterministic Bill of Materials (BoM) table for EPC procurement."""
    dc_cable_m = max(120, int(round(string_count * 65)))
    ac_route_m = 0.0
    for route in cable_routes:
        for i in range(len(route) - 1):
            ac_route_m += math.hypot(route[i + 1][0] - route[i][0], route[i + 1][1] - route[i][1])
    ac_cable_m = max(60, int(round(ac_route_m * 1.15)))
    steel_tons = round(system_kwp * (0.042 if installation_type == "land_parcel" else 0.014), 1)
    mc4_pairs = string_count * 2

    rows = [
        {"item": "PV Güneş Paneli (DC)", "spec": f"{panel_watt_p} Wp Monokristal / TOPCon", "qty": f"{panel_count:,} adet ({system_kwp:,.2f} kWp)".replace(",", ".")},
        {"item": "String İnvertör Grubu (DC→AC)", "spec": inverter_summary, "qty": f"{string_count} DC Dizi | AG: {tr_info['lv_current_a']:.0f} A"},
        {"item": "Trafo Köşkü & OG Hücreleri", "spec": f"{tr_info['summary']} • {tr_info['mv_cells']}", "qty": f"~${tr_info['est_usd']:,.0f} | OG: {tr_info['mv_current_a']:.1f} A" if tr_info['est_usd'] > 0 else "AG Bağlantı"},
        {"item": "Konstrüksiyon Sistemi", "spec": "Sıcak Daldırma Galvaniz Çelik" if installation_type == "land_parcel" else "Alüminyum Çatı Ray & Kelepçe", "qty": f"~{steel_tons} ton"},
        {"item": "DC Solar Kablo (6 mm²)", "spec": "H1Z2Z2-K Çift İzoleli (+/−)", "qty": f"~{dc_cable_m:,} m".replace(",", ".")},
        {"item": "AC Toplama Kablosu & MC4", "spec": "N2XH / NYY Alçak Gerilim + MC4", "qty": f"~{ac_cable_m:,} m | {mc4_pairs} çift MC4".replace(",", ".")},
    ]
    if enh_distance_m > 0:
        rows.append({
            "item": f"ENH Şebeke Bağlantı Hattı ({tr_info['mv_kv']:g} kV)",
            "spec": "Orta Gerilim Direk / Yeraltı Kablo Hattı",
            "qty": f"{enh_distance_m:,.0f} m (~${tr_info['enh_usd']:,.0f})".replace(",", "."),
        })
    return rows


def _export_dxf(
    outer_polygons: list[list[tuple[float, float]]],
    usable_polygons: list[list[tuple[float, float]]],
    obstacle_polygons: list[list[tuple[float, float]]],
    panel_polygons: list[list[tuple[float, float]]],
    transformer_boxes: list[list[tuple[float, float]]],
    inverter_positions: list[tuple[float, float]],
    cable_routes: list[list[tuple[float, float]]],
    ridge_line: list[tuple[float, float]],
    system_kwp: float,
    inverter_summary: str,
    transformer_summary: str,
    mode_label: str,
    dxf_path: Path,
) -> None:
    """Write boundary, setback, obstacles, PV panels, transformers, inverters, ridge & AC cables to R2010 DXF."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    msp = doc.modelspace()

    doc.layers.add("ROOF_BOUNDARY", color=7)
    doc.layers.add("USABLE_AREA", color=3)
    doc.layers.add("ROOF_RIDGE", color=40)
    doc.layers.add("OBSTACLES", color=1)
    doc.layers.add("SOLAR_PANELS", color=5)
    doc.layers.add("TRANSFORMER_KIOSK", color=30)
    doc.layers.add("INVERTERS", color=2)
    doc.layers.add("AC_CABLES", color=4)
    doc.layers.add("ANNOTATIONS", color=2)

    for poly_coords in outer_polygons:
        if len(poly_coords) >= 3:
            msp.add_lwpolyline(poly_coords, close=True, dxfattribs={"layer": "ROOF_BOUNDARY"})
    for usable_coords in usable_polygons:
        if len(usable_coords) >= 3:
            msp.add_lwpolyline(usable_coords, close=True, dxfattribs={"layer": "USABLE_AREA"})
    if len(ridge_line) == 2:
        msp.add_lwpolyline(ridge_line, close=False, dxfattribs={"layer": "ROOF_RIDGE"})

    for obs in obstacle_polygons:
        if len(obs) >= 3:
            msp.add_lwpolyline(obs, close=True, dxfattribs={"layer": "OBSTACLES"})

    for panel in panel_polygons:
        msp.add_lwpolyline(panel, close=True, dxfattribs={"layer": "SOLAR_PANELS"})

    for tr_box in transformer_boxes:
        if len(tr_box) >= 3:
            msp.add_lwpolyline(tr_box, close=True, dxfattribs={"layer": "TRANSFORMER_KIOSK"})
            cx = sum(p[0] for p in tr_box) / len(tr_box)
            cy = sum(p[1] for p in tr_box) / len(tr_box)
            msp.add_text("TRAFO KOSK", height=0.7, dxfattribs={"layer": "TRANSFORMER_KIOSK", "insert": (cx - 2.2, cy - 0.3)})

    for ix, iy in inverter_positions:
        msp.add_lwpolyline(
            [(ix - 0.6, iy - 0.4), (ix + 0.6, iy - 0.4), (ix + 0.6, iy + 0.4), (ix - 0.6, iy + 0.4)],
            close=True,
            dxfattribs={"layer": "INVERTERS"},
        )

    for route in cable_routes:
        if len(route) >= 2:
            msp.add_lwpolyline(route, close=False, dxfattribs={"layer": "AC_CABLES"})

    all_pts = [p for poly in outer_polygons for p in poly] or [(0.0, 0.0)]
    min_x = min(p[0] for p in all_pts)
    min_y = min(p[1] for p in all_pts)
    label = (
        f"SolarAgent AI [{mode_label}] | Panels: {len(panel_polygons)} | "
        f"DC: {system_kwp:.2f} kWp | Inv: {inverter_summary} | TR: {transformer_summary}"
    )
    msp.add_text(
        label,
        height=0.8,
        dxfattribs={"layer": "ANNOTATIONS", "insert": (min_x, min_y - 2.2)},
    )

    dxf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(dxf_path))


def _extract_polygons(geom) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom] if geom.area > 0.1 else []
    if geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        out: list[Polygon] = []
        for g in geom.geoms:
            out.extend(_extract_polygons(g))
        return out
    return []


def calculate_roof_layout(roof_input: RoofInput, output_dir: str) -> GeometryResult:
    """Compute usable area, obstacle subtraction, optimal panel array, inverter sizing & DXF."""
    raw_polys: list[Polygon] = []
    for raw_ring in [roof_input.polygon_coords, *roof_input.extra_polygons]:
        if len(raw_ring) >= 3:
            p = Polygon(raw_ring)
            if not p.is_valid:
                p = p.buffer(0)
            if not p.is_empty and p.area > 0:
                raw_polys.append(p)

    if not raw_polys:
        raise ValueError("Invalid roof/parcel polygon with zero area.")

    # Weld touching adjacent parcels (tevhid) using 0.2m tolerance to remove TKGM rounding slivers
    if roof_input.merge_parcels and len(raw_polys) > 1:
        merged = unary_union([p.buffer(0.20, join_style="mitre") for p in raw_polys]).buffer(-0.20, join_style="mitre")
        site_polys = _extract_polygons(merged) or raw_polys
    else:
        site_polys = raw_polys

    # Keep original individual outer rings for accurate visual display of all selected parcels
    outer_polygons_coords: list[list[tuple[float, float]]] = [
        [(round(x, 3), round(y, 3)) for x, y in list(p.exterior.coords)[:-1]]
        for p in raw_polys
    ]
    gross_area = round(sum(p.area for p in site_polys), 2)

    # 1. Perimeter setback per polygon part
    inset_polys: list[Polygon] = []
    for sp in site_polys:
        if roof_input.installation_type == "land_parcel":
            ip = _inset_land_parcel(sp, roof_input.land_setback_m)
        else:
            ip = _shrink_polygon_to_margin(sp, roof_input.obstacle_margin_ratio)
        if not ip.is_empty and ip.area > 0:
            inset_polys.append(ip)

    if not inset_polys:
        inset_polys = site_polys

    inset_union = unary_union(inset_polys) if len(inset_polys) > 1 else inset_polys[0]
    usable_polys_list = _extract_polygons(inset_union) or inset_polys
    usable_polygons_coords: list[list[tuple[float, float]]] = [
        [(round(x, 3), round(y, 3)) for x, y in list(p.exterior.coords)[:-1]]
        for p in usable_polys_list
    ]
    largest_usable = max(usable_polys_list, key=lambda g: g.area)
    usable_exterior_coords = [
        (round(x, 3), round(y, 3)) for x, y in list(largest_usable.exterior.coords)[:-1]
    ]

    # 2. Subtract obstacles (chimneys, HVAC, skylights, rocks) with 0.5m clearance
    valid_obstacles: list[list[tuple[float, float]]] = []
    obs_shapes: list[Polygon] = []
    for obs_pts in roof_input.obstacle_polygons:
        if len(obs_pts) >= 3:
            op = Polygon(obs_pts)
            if not op.is_valid:
                op = op.buffer(0)
            if not op.is_empty and op.area > 0:
                valid_obstacles.append([(round(x, 3), round(y, 3)) for x, y in obs_pts])
                obs_shapes.append(op.buffer(0.5, join_style="mitre"))

    usable_geom = inset_union.difference(unary_union(obs_shapes)) if obs_shapes else inset_union
    net_area = round(max(0.0, usable_geom.area), 2)

    # 3. Resolve panel physical dimensions (catalog vs custom user override)
    if roof_input.panel_watt_p in PANEL_SPECS and (
        abs(roof_input.panel_width_m - 1.134) < 1e-4 and abs(roof_input.panel_height_m - 2.278) < 1e-4
    ):
        panel_w, panel_h = PANEL_SPECS[roof_input.panel_watt_p]
    else:
        panel_w, panel_h = roof_input.panel_width_m, roof_input.panel_height_m

    # 4. Panel placement (Land 1P/2P/2L South tables vs. Rooftop flat/gable/shed)
    primary_roof_coords = outer_polygons_coords[0]
    inter_row_used = roof_input.row_spacing_m
    layout_used = "rooftop"
    ridge_line: list[tuple[float, float]] = []
    panel_sides: list[int] = []
    roof_type_used = "flat"
    roof_pitch_used = 0.0

    if roof_input.installation_type == "land_parcel":
        align_angle = 0.0
        if (roof_input.table_layout or "AUTO").upper() == "AUTO":
            # Evaluate 2P, 2L, 1P deterministically and pick the layout maximizing total installed panels/kWp
            # (with slight 3% preference for industry-standard 2P on near-ties due to lower steel/piling cost)
            best_score = -1.0
            placed_polys = []
            inter_row_used = 0.0
            layout_used = "2P"
            for cand_layout in ("2P", "2L", "1P"):
                cand_polys, cand_gap = _grid_place_land_2p(
                    usable_geom,
                    panel_w=panel_w,
                    panel_h=panel_h,
                    tilt_deg=roof_input.tilt_deg,
                    col_gap=roof_input.col_spacing_m,
                    latitude=roof_input.latitude,
                    table_layout=cand_layout,
                    manual_row_gap_m=roof_input.land_row_gap_m,
                    service_gap_every=roof_input.service_gap_every,
                    service_gap_m=roof_input.service_gap_m,
                )
                weight = 1.03 if cand_layout == "2P" else 1.0
                score = len(cand_polys) * weight
                if score > best_score:
                    best_score = score
                    placed_polys = cand_polys
                    inter_row_used = cand_gap
                    layout_used = f"Oto→{cand_layout}"
        else:
            layout_used = roof_input.table_layout
            placed_polys, inter_row_used = _grid_place_land_2p(
                usable_geom,
                panel_w=panel_w,
                panel_h=panel_h,
                tilt_deg=roof_input.tilt_deg,
                col_gap=roof_input.col_spacing_m,
                latitude=roof_input.latitude,
                table_layout=roof_input.table_layout,
                manual_row_gap_m=roof_input.land_row_gap_m,
                service_gap_every=roof_input.service_gap_every,
                service_gap_m=roof_input.service_gap_m,
            )
        panel_sides = [0] * len(placed_polys)
    else:
        roof_type_used = roof_input.roof_type or "flat"
        roof_pitch_used = round(float(roof_input.roof_pitch_deg), 1) if roof_type_used != "flat" else 0.0
        align_angle = _longest_edge_angle_deg(primary_roof_coords) if (roof_input.align_to_roof_edge or roof_type_used != "flat") else 0.0
        site_union_pre = unary_union(site_polys)
        pivot = site_union_pre.centroid
        rotated_outer = (
            affinity.rotate(site_union_pre, -align_angle, origin=pivot)
            if abs(align_angle) > 0.1
            else site_union_pre
        )
        rotated_usable = (
            affinity.rotate(usable_geom, -align_angle, origin=pivot)
            if abs(align_angle) > 0.1
            else usable_geom
        )

        if roof_type_used == "gable":
            # Pitched triangular (beşik) roof: ridge runs along longest-edge axis through center Y
            o_minx, o_miny, o_maxx, o_maxy = rotated_outer.bounds
            mid_y = (o_miny + o_maxy) / 2.0
            ridge_local = LineString([(o_minx, mid_y), (o_maxx, mid_y)])
            ridge_clipped = ridge_local.intersection(rotated_outer)
            if not ridge_clipped.is_empty:
                r_bounds = ridge_clipped.bounds
                r_pts_local = [(r_bounds[0], mid_y), (r_bounds[2], mid_y)]
            else:
                r_pts_local = [(o_minx, mid_y), (o_maxx, mid_y)]

            if abs(align_angle) > 0.1:
                r_line_rot = affinity.rotate(LineString(r_pts_local), align_angle, origin=pivot)
                ridge_line = [(round(c[0], 3), round(c[1], 3)) for c in list(r_line_rot.coords)[:2]]
            else:
                ridge_line = [(round(c[0], 3), round(c[1], 3)) for c in r_pts_local]

            # Flush coplanar mounting: projected height = ph * cos(pitch), minimal clamp row gap (0.06m)
            cos_p = math.cos(math.radians(max(5.0, min(45.0, roof_pitch_used))))
            flush_row_gap = min(0.10, max(0.04, roof_input.col_spacing_m))
            inter_row_used = flush_row_gap
            ridge_clearance = 0.30

            front_geom = rotated_usable.intersection(box(o_minx - 2, o_miny - 2, o_maxx + 2, mid_y - ridge_clearance))
            back_geom = rotated_usable.intersection(box(o_minx - 2, mid_y + ridge_clearance, o_maxx + 2, o_maxy + 2))

            def _best_slope_panels(slope_g) -> list[Polygon]:
                if slope_g.is_empty:
                    return []
                p_port = _grid_place_rooftop(slope_g, panel_w, panel_h * cos_p, roof_input.col_spacing_m, flush_row_gap)
                p_land = _grid_place_rooftop(slope_g, panel_h, panel_w * cos_p, roof_input.col_spacing_m, flush_row_gap)
                return p_port if len(p_port) >= len(p_land) else p_land

            front_local = _best_slope_panels(front_geom)
            back_local = _best_slope_panels(back_geom) if roof_input.gable_use_both_sides else []
            combined_local = front_local + back_local
            panel_sides = ([1] * len(front_local)) + ([-1] * len(back_local))
            layout_used = "Beşik Çatı (2 Yüz)" if roof_input.gable_use_both_sides else "Beşik Çatı (Güney Yüz)"
            placed_polys = (
                [affinity.rotate(p, align_angle, origin=pivot) for p in combined_local]
                if abs(align_angle) > 0.1
                else combined_local
            )
        elif roof_type_used == "shed":
            # Single-slope (sundurma) roof: coplanar flush panels with cos(pitch) projection
            cos_p = math.cos(math.radians(max(5.0, min(45.0, roof_pitch_used))))
            flush_row_gap = min(0.10, max(0.04, roof_input.col_spacing_m))
            inter_row_used = flush_row_gap
            portrait = _grid_place_rooftop(rotated_usable, panel_w, panel_h * cos_p, roof_input.col_spacing_m, flush_row_gap)
            landscape = _grid_place_rooftop(rotated_usable, panel_h, panel_w * cos_p, roof_input.col_spacing_m, flush_row_gap)
            best_local = portrait if len(portrait) >= len(landscape) else landscape
            panel_sides = [1] * len(best_local)
            layout_used = "Tek Eğimli Çatı"
            placed_polys = (
                [affinity.rotate(p, align_angle, origin=pivot) for p in best_local]
                if abs(align_angle) > 0.1
                else best_local
            )
        else:
            portrait = _grid_place_rooftop(
                rotated_usable, panel_w, panel_h, roof_input.col_spacing_m, roof_input.row_spacing_m
            )
            landscape = _grid_place_rooftop(
                rotated_usable, panel_h, panel_w, roof_input.col_spacing_m, roof_input.row_spacing_m
            )
            best_local = portrait if len(portrait) >= len(landscape) else landscape
            panel_sides = [0] * len(best_local)
            layout_used = "Düz Çatı"
            placed_polys = (
                [affinity.rotate(p, align_angle, origin=pivot) for p in best_local]
                if abs(align_angle) > 0.1
                else best_local
            )

    site_union = unary_union(site_polys)
    pre_panel_count = len(placed_polys)
    pre_kwp = round(pre_panel_count * roof_input.panel_watt_p / 1000.0, 2)
    pre_inv_ac, _, _, _, pre_inv_units = _size_inverters(pre_kwp, pre_panel_count, roof_input.target_dc_ac_ratio)
    pre_tr = _size_transformer(
        pre_inv_ac,
        roof_input.installation_type,
        mv_voltage_kv=roof_input.mv_voltage_kv,
        transformer_type=roof_input.transformer_type,
        enh_distance_m=roof_input.enh_distance_m,
    )

    tr_boxes, inv_positions, cable_routes, placed_polys = _place_electrical_equipment(
        site_union=site_union,
        usable_geom=usable_geom,
        placed_polys=placed_polys,
        transformer_count=pre_tr["count"],
        inverter_unit_count=pre_inv_units,
        installation_type=roof_input.installation_type,
    )
    # Keep panel_sides length aligned if transformer exclusion removed panels on rooftop
    if len(panel_sides) != len(placed_polys):
        if roof_type_used == "gable" and len(ridge_line) == 2:
            rx1, ry1 = ridge_line[0]
            rx2, ry2 = ridge_line[1]
            dx, dy = rx2 - rx1, ry2 - ry1
            panel_sides = [
                1 if ((p.centroid.x - rx1) * dy - (p.centroid.y - ry1) * dx) >= 0 else -1
                for p in placed_polys
            ]
        elif roof_type_used == "shed":
            panel_sides = [1] * len(placed_polys)
        else:
            panel_sides = [0] * len(placed_polys)

    panel_polygons = [
        [(round(px, 3), round(py, 3)) for px, py in list(p.exterior.coords)[:4]]
        for p in placed_polys
    ]

    panel_count = len(panel_polygons)
    system_kwp = round(panel_count * roof_input.panel_watt_p / 1000.0, 2)
    inv_ac, dc_ac, inv_summary, strings, inv_unit_count = _size_inverters(
        system_kwp, panel_count, roof_input.target_dc_ac_ratio
    )
    tr_info = _size_transformer(
        inv_ac,
        roof_input.installation_type,
        mv_voltage_kv=roof_input.mv_voltage_kv,
        transformer_type=roof_input.transformer_type,
        enh_distance_m=roof_input.enh_distance_m,
    )
    bom_summary = _build_bom_summary(
        panel_count=panel_count,
        panel_watt_p=roof_input.panel_watt_p,
        system_kwp=system_kwp,
        inverter_summary=inv_summary,
        tr_info=tr_info,
        string_count=strings,
        cable_routes=cable_routes,
        installation_type=roof_input.installation_type,
        enh_distance_m=roof_input.enh_distance_m,
    )

    mode_label = f"ARAZI GES {layout_used}" if roof_input.installation_type == "land_parcel" else "CATI GES"
    if len(raw_polys) > 1:
        mode_label += f" ({len(raw_polys)} PARSEL)"
    dxf_path = Path(output_dir) / "solar_roof_layout.dxf"
    _export_dxf(
        outer_polygons=outer_polygons_coords,
        usable_polygons=usable_polygons_coords,
        obstacle_polygons=valid_obstacles,
        panel_polygons=panel_polygons,
        transformer_boxes=tr_boxes,
        inverter_positions=inv_positions,
        cable_routes=cable_routes,
        ridge_line=ridge_line,
        system_kwp=system_kwp,
        inverter_summary=inv_summary,
        transformer_summary=tr_info["summary"],
        mode_label=mode_label,
        dxf_path=dxf_path,
    )

    return GeometryResult(
        installation_type=roof_input.installation_type,
        gross_area_m2=gross_area,
        net_usable_area_m2=net_area,
        usable_polygon_coords=usable_exterior_coords,
        outer_polygons=outer_polygons_coords,
        usable_polygons=usable_polygons_coords,
        obstacle_polygons=valid_obstacles,
        panel_count=panel_count,
        panel_watt_p=roof_input.panel_watt_p,
        system_kwp=system_kwp,
        alignment_angle_deg=align_angle,
        roof_type=roof_type_used,
        roof_pitch_deg=roof_pitch_used,
        ridge_line=ridge_line,
        panel_sides=panel_sides,
        inter_row_gap_m=round(inter_row_used, 2),
        table_layout=layout_used,
        inverter_kw_ac=inv_ac,
        dc_ac_ratio=dc_ac,
        inverter_summary=inv_summary,
        string_count=strings,
        mv_voltage_kv=tr_info["mv_kv"],
        transformer_kva=tr_info["total_kva"],
        transformer_count=tr_info["count"],
        transformer_type_label=tr_info["type_label"],
        mv_cell_summary=tr_info["mv_cells"],
        lv_current_a=tr_info["lv_current_a"],
        mv_current_a=tr_info["mv_current_a"],
        enh_distance_m=roof_input.enh_distance_m,
        enh_estimated_usd=tr_info["enh_usd"],
        transformer_summary=tr_info["summary"],
        transformer_estimated_usd=tr_info["est_usd"],
        transformer_boxes=tr_boxes,
        inverter_positions=inv_positions,
        cable_routes=cable_routes,
        bom_summary=bom_summary,
        panel_polygons=panel_polygons,
        dxf_path=str(dxf_path),
    )
