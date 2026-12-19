/* SolarAgent AI — Main Studio Controller (3D Twin, Satellite GIS, TKGM PDF, CAD & ROI) */

(() => {
  'use strict';

  const MONTHS_TR = ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara'];
  const TOKEN_KEY = 'solaragent_auth_token';

  const state = {
    scenarios: [],
    authToken: localStorage.getItem(TOKEN_KEY) || '',
    authUser: null,
    companySettings: null,
    loadedProjectId: null,
    loadedProjectCode: '',
    pendingOpenProjectId: null,
    lastAnalyzePayload: null,
    discountPct: 0.0,
    installationType: 'rooftop',
    roofType: 'flat',
    panelWatt: 550,
    customPanel: false,
    tableLayout: 'AUTO',
    parcels: [], // [{ label, areaM2, latlon, meta }]
    latlonOuter: [],
    latlonExtra: [],
    latlonObstacles: [],
    uploadedBillPath: null,
    activeBillPresetId: 'konya',
    billDirty: false,

    // Map & drawing
    map: null,
    mapLayerKey: 'google',
    baseLayers: {},
    outerLayerGroup: null,
    outerPolygonLayer: null,
    obstacleLayerGroup: null,
    drawMode: null,
    appendParcelOnPick: false,
    draftPoints: [],
    draftPolyline: null,
    draftMarkers: [],

    // 2D CAD Canvas
    lastAnalysis: null,
    cadZoom: 1.0,
    cadPanX: 0,
    cadPanY: 0,
    isDraggingCad: false,
    dragStartX: 0,
    dragStartY: 0,

    // Sun simulation loop
    sunPlaying: false,
    sunAnimId: null,

    // Charts
    monthlyChart: null,
    cashflowChart: null,
  };

  const $ = (id) => document.getElementById(id);

  function showStudioToast(msg) {
    const el = $('studioToast');
    if (!el) return;
    el.textContent = msg;
    el.classList.remove('hidden');
    clearTimeout(showStudioToast._t);
    showStudioToast._t = setTimeout(() => el.classList.add('hidden'), 3400);
  }

  function authHeaders(extra = {}) {
    const h = { ...extra };
    if (state.authToken) h.Authorization = `Bearer ${state.authToken}`;
    return h;
  }

  // ── Smooth Animated Counter ──────────────────────────────────────────
  function animateNumber(el, targetValue, decimals = 0) {
    if (!el) return;
    const startVal = parseFloat(el.dataset.val || '0') || 0;
    el.dataset.val = String(targetValue);
    const duration = 560;
    const t0 = performance.now();

    function tick(now) {
      const p = Math.min(1, (now - t0) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      const cur = startVal + (targetValue - startVal) * eased;
      el.textContent = cur.toLocaleString('tr-TR', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      });
      if (p < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  function estimateLatLonAreaM2(pts) {
    if (!pts || pts.length < 3) return 0;
    const meanLat = pts.reduce((s, p) => s + p[0], 0) / pts.length;
    const mLat = 111132.92;
    const mLon = 111412.84 * Math.cos((meanLat * Math.PI) / 180);
    let area = 0;
    for (let i = 0; i < pts.length; i++) {
      const j = (i + 1) % pts.length;
      area += pts[i][1] * mLon * (pts[j][0] * mLat) - pts[j][1] * mLon * (pts[i][0] * mLat);
    }
    return Math.abs(area) / 2;
  }

  function updateLiveAreaBadge() {
    const polys = state.latlonOuter.length >= 3 ? [state.latlonOuter, ...state.latlonExtra] : [];
    const area = polys.reduce((sum, p) => sum + estimateLatLonAreaM2(p), 0);
    const el = $('liveAreaReadout');
    if (el) {
      const donum = (area / 1000).toFixed(2);
      const countTxt = polys.length > 1 ? ` • ${polys.length} Parsel` : '';
      el.innerHTML = `Brüt Saha: <strong>${Math.round(area).toLocaleString('tr-TR')} m²</strong> (${donum} dönüm${countTxt})`;
    }
  }

  function syncParcelsToState() {
    if (state.parcels.length > 0) {
      state.latlonOuter = state.parcels[0].latlon;
      state.latlonExtra = state.parcels.slice(1).map((p) => p.latlon);
    } else {
      state.latlonOuter = [];
      state.latlonExtra = [];
    }
    renderParcelChips();
  }

  function renderParcelChips() {
    const box = $('multiParcelBox');
    const list = $('parcelChipsList');
    const lbl = $('mpCountLabel');
    if (!box || !list) return;
    if (state.parcels.length <= 1) {
      box.classList.add('hidden');
      list.innerHTML = '';
      return;
    }
    const totalM2 = state.parcels.reduce((s, p) => s + (p.areaM2 || 0), 0);
    lbl.textContent = `${state.parcels.length} Parsel • ${(totalM2 / 1000).toFixed(2)} Dönüm`;
    list.innerHTML = '';
    state.parcels.forEach((p, idx) => {
      const chip = document.createElement('span');
      chip.className = 'p-chip';
      const dn = ((p.areaM2 || 0) / 1000).toFixed(1);
      chip.innerHTML = `<span>${p.label} (${dn} dn)</span>`;
      const rm = document.createElement('button');
      rm.type = 'button';
      rm.title = 'Parseli çıkar';
      rm.textContent = '×';
      rm.addEventListener('click', () => {
        state.parcels.splice(idx, 1);
        syncParcelsToState();
        renderMapPolygons(true);
        if (state.latlonOuter.length >= 3) runAnalysis(false);
      });
      chip.appendChild(rm);
      list.appendChild(chip);
    });
    box.classList.remove('hidden');
  }

  // ── Satellite Map Initialization & Drawing ───────────────────────────
  function initMap() {
    if (typeof L === 'undefined') return;
    const map = L.map('satelliteMap', {
      zoomControl: false,
      attributionControl: false,
      maxZoom: 22,
    }).setView([37.9492, 32.5734], 18);

    L.control.zoom({ position: 'bottomright' }).addTo(map);

    // Google Hybrid (Satellite + crisp Turkish labels built-in) with maxNativeZoom: 18
    // prevents "Map data not yet available" gray tiles at close zoom (19-22) in rural Turkey!
    const googleSat = L.tileLayer(
      'https://mt{s}.google.com/vt/lyrs=y&x={x}&y={y}&z={z}',
      { subdomains: ['0', '1', '2', '3'], maxNativeZoom: 18, maxZoom: 22 }
    );
    const esriSat = L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      { maxNativeZoom: 17, maxZoom: 22 }
    );
    state.baseLayers = { google: googleSat, esri: esriSat };
    googleSat.addTo(map);

    state.map = map;
    state.outerLayerGroup = L.featureGroup().addTo(map);
    state.obstacleLayerGroup = L.layerGroup().addTo(map);

    map.on('click', async (e) => {
      if (state.drawMode === 'tkgm_pick') {
        await pickTkgmParcelAtCoord(e.latlng.lat, e.latlng.lng);
        return;
      }
      if (!state.drawMode) return;
      addDraftVertex(e.latlng.lat, e.latlng.lng);
    });

    map.on('dblclick', (e) => {
      if (!state.drawMode) return;
      L.DomEvent.stopPropagation(e);
      finishDrawing();
    });
  }

  function renderMapPolygons(fitBounds = true) {
    if (!state.map) return;

    if (state.outerLayerGroup) state.outerLayerGroup.clearLayers();
    state.outerPolygonLayer = null;
    state.obstacleLayerGroup.clearLayers();

    const polys = state.latlonOuter.length >= 3 ? [state.latlonOuter, ...state.latlonExtra] : [];
    const isLand = state.installationType === 'land_parcel';
    polys.forEach((pts, idx) => {
      if (pts.length < 3) return;
      const layer = L.polygon(pts, {
        color: isLand ? '#34D399' : '#FBBF24',
        weight: idx === 0 ? 2.8 : 2.3,
        dashArray: idx === 0 ? null : '6, 4',
        fillColor: isLand ? (idx % 2 === 0 ? '#10B981' : '#06B6D4') : '#3B82F6',
        fillOpacity: 0.24,
      }).addTo(state.outerLayerGroup);
      if (idx === 0) state.outerPolygonLayer = layer;
    });

    if (fitBounds && polys.length > 0 && state.outerLayerGroup.getLayers().length > 0) {
      state.map.fitBounds(state.outerLayerGroup.getBounds(), {
        padding: [48, 48],
        maxZoom: 20,
      });
    }

    for (const obs of state.latlonObstacles) {
      if (obs.length >= 3) {
        L.polygon(obs, {
          color: '#F87171',
          weight: 2,
          fillColor: '#DC2626',
          fillOpacity: 0.5,
        }).addTo(state.obstacleLayerGroup);
      }
    }

    updateLiveAreaBadge();
  }

  async function pickTkgmParcelAtCoord(lat, lng) {
    $('mapHintBar').innerHTML = `TKGM Tapu Kadastro'dan (${lat.toFixed(5)}, ${lng.toFixed(5)}) parsel sınırı sorgulanıyor...`;
    try {
      const resp = await fetch(`/api/tkgm/by-coord?lat=${lat}&lon=${lng}`);
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || 'Parsel bulunamadı');

      const appendMode = state.appendParcelOnPick;
      if (!appendMode) {
        state.drawMode = null;
        $('btnClickTkgmParcel').classList.remove('active');
        if ($('btnClickAddTkgmParcel')) $('btnClickAddTkgmParcel').classList.remove('active');
        if (state.map) state.map.getContainer().style.cursor = '';
      }
      applyRealParcelResponse(
        data,
        appendMode ? 'EKLENEN RESMİ TKGM PARSELİ' : 'HARİTADAN SEÇİLEN RESMİ TKGM PARSELİ',
        appendMode
      );
    } catch (err) {
      $('mapHintBar').innerHTML = `⚠️ ${err.message}`;
    }
  }

  function startDrawing(mode, appendParcel = false) {
    cancelDraft();
    state.drawMode = mode;
    state.appendParcelOnPick = Boolean(appendParcel);
    if (state.map) {
      state.map.invalidateSize();
      state.map.getContainer().style.cursor = 'crosshair';
      if (mode !== 'tkgm_pick') state.map.doubleClickZoom.disable();
    }

    $('btnClickTkgmParcel').classList.toggle('active', mode === 'tkgm_pick' && !appendParcel);
    if ($('btnClickAddTkgmParcel')) {
      $('btnClickAddTkgmParcel').classList.toggle('active', mode === 'tkgm_pick' && appendParcel);
    }
    $('btnDrawOuter').classList.toggle('active', mode === 'outer');
    $('btnDrawObstacle').classList.toggle('active', mode === 'obstacle');
    $('btnFinishDraw').classList.toggle('hidden', mode === 'tkgm_pick');

    if (mode === 'tkgm_pick' && appendParcel) {
      $('mapHintBar').innerHTML = '<strong>+ Parsel Ekle Modu:</strong> Yan yana eklemek istediğiniz diğer parsellere tek tek tıklayın; hepsi otomatik birleşir!';
    } else if (mode === 'tkgm_pick') {
      $('mapHintBar').innerHTML = 'Uydu haritasında <strong>herhangi bir arsanın veya parselin içine bir kez tıklayın</strong>; resmi yamuk TKGM sınırı ve dönümü otomatik gelir!';
    } else if (mode === 'outer') {
      $('mapHintBar').innerHTML = 'Uydu görüntüsünde çatı veya arsanızın köşelerine sırayla tıklayın. Bitince <strong>Çizimi Tamamla ✓</strong> butonuna basın.';
    } else {
      $('mapHintBar').innerHTML = 'Çatı üzerindeki baca/klima köşelerine tıklayın, ardından <strong>Çizimi Tamamla ✓</strong> butonuna basın.';
    }
  }

  function addDraftVertex(lat, lng) {
    state.draftPoints.push([lat, lng]);
    if (!state.map) return;

    const color = state.drawMode === 'outer' ? '#FBBF24' : '#F87171';
    const m = L.circleMarker([lat, lng], {
      radius: 5,
      color: '#FFFFFF',
      weight: 2,
      fillColor: color,
      fillOpacity: 1,
    }).addTo(state.map);
    state.draftMarkers.push(m);

    if (state.draftPolyline) state.map.removeLayer(state.draftPolyline);
    state.draftPolyline = L.polygon(state.draftPoints, {
      color,
      weight: 2,
      dashArray: '5, 5',
      fillOpacity: 0.2,
    }).addTo(state.map);

    if (state.drawMode === 'outer' && state.draftPoints.length >= 3) {
      const area = Math.round(estimateLatLonAreaM2(state.draftPoints));
      $('mapHintBar').innerHTML = `Çizilen Saha: <strong>${area.toLocaleString('tr-TR')} m²</strong> (${state.draftPoints.length} köşe) — Kaydetmek için <strong>Çizimi Tamamla ✓</strong> butonuna basın.`;
    }
  }

  function cancelDraft() {
    if (state.map) {
      if (state.draftPolyline) state.map.removeLayer(state.draftPolyline);
      state.draftMarkers.forEach((m) => state.map.removeLayer(m));
      state.map.doubleClickZoom.enable();
      state.map.getContainer().style.cursor = '';
    }
    state.draftPolyline = null;
    state.draftMarkers = [];
    state.draftPoints = [];
    state.drawMode = null;
    state.appendParcelOnPick = false;
    $('btnClickTkgmParcel').classList.remove('active');
    if ($('btnClickAddTkgmParcel')) $('btnClickAddTkgmParcel').classList.remove('active');
    $('btnDrawOuter').classList.remove('active');
    $('btnDrawObstacle').classList.remove('active');
    $('btnFinishDraw').classList.add('hidden');
  }

  function finishDrawing() {
    const mode = state.drawMode;
    const pts = [...state.draftPoints];
    cancelDraft();
    if (pts.length < 3) {
      $('mapHintBar').innerHTML = 'Poligon için en az 3 köşe seçilmelidir.';
      return;
    }
    if (mode === 'outer') {
      state.parcels = [];
      renderParcelChips();
      state.latlonOuter = pts;
      state.latlonExtra = [];
      state.latlonObstacles = [];
      $('parcelMetaBadge').classList.add('hidden');
    } else if (mode === 'obstacle') {
      state.latlonObstacles.push(pts);
    }
    renderMapPolygons(false);
    runAnalysis(true);
  }

  // ── Smart Multi-Source Address Search & Autocomplete ─────────────────
  let geocodeTimer = null;

  async function fetchGeocodeResults(q) {
    const resp = await fetch(`/api/geocode?q=${encodeURIComponent(q)}`);
    if (!resp.ok) return [];
    const data = await resp.json();
    return data.results || [];
  }

  function flyToAddressResult(item) {
    $('addressSuggestions').classList.add('hidden');
    $('inpSmartAddress').value = item.label;
    switchStageView('map');
    setTimeout(() => {
      if (state.map) {
        state.map.invalidateSize();
        state.map.flyTo([item.lat, item.lon], 18, { duration: 1.25 });
      }
      $('mapHintBar').innerHTML = `Konuma gidildi: <strong>${item.label}</strong> — Şimdi <strong>Yeni Çatı / Arsa Çiz</strong> butonuna basıp sahanızı işaretleyin.`;
      $('studioSection').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 80);
  }

  function wireSmartGeocoder() {
    const inp = $('inpSmartAddress');
    const menu = $('addressSuggestions');

    inp.addEventListener('input', () => {
      clearTimeout(geocodeTimer);
      const q = inp.value.trim();
      if (q.length < 2) {
        menu.classList.add('hidden');
        return;
      }
      geocodeTimer = setTimeout(async () => {
        const items = await fetchGeocodeResults(q);
        if (!items.length) {
          menu.classList.add('hidden');
          return;
        }
        menu.innerHTML = '';
        items.forEach((it) => {
          const div = document.createElement('div');
          div.className = 'ac-item';
          div.textContent = it.label;
          div.addEventListener('click', () => flyToAddressResult(it));
          menu.appendChild(div);
        });
        menu.classList.remove('hidden');
      }, 280);
    });

    $('btnSmartSearch').addEventListener('click', async () => {
      const q = inp.value.trim();
      if (q.length < 2) return;
      const items = await fetchGeocodeResults(q);
      if (items.length > 0) flyToAddressResult(items[0]);
    });

    // Inline map search bar too
    $('btnMapSearch').addEventListener('click', async () => {
      const q = $('inpMapSearch').value.trim();
      if (q.length < 2) return;
      const items = await fetchGeocodeResults(q);
      if (items.length > 0 && state.map) {
        state.map.flyTo([items[0].lat, items[0].lon], 18, { duration: 1.2 });
        $('mapHintBar').innerHTML = `Konuma gidildi: <strong>${items[0].label}</strong> — <strong>Yeni Çatı / Arsa Çiz</strong> ile sınırları belirleyin.`;
      }
    });
    $('inpMapSearch').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') $('btnMapSearch').click();
    });

    document.addEventListener('click', (e) => {
      if (!e.target.closest('.ac-wrap')) menu.classList.add('hidden');
    });
  }

  // ── 2D AutoCAD Vector Canvas ─────────────────────────────────────────
  function getCadTransform(canvas, roofPts) {
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.width / dpr;
    const h = canvas.height / dpr;
    const pad = 48;

    const xs = roofPts.map((p) => p[0]);
    const ys = roofPts.map((p) => p[1]);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const spanX = Math.max(0.1, maxX - minX);
    const spanY = Math.max(0.1, maxY - minY);

    const baseScale = Math.min((w - pad * 2) / spanX, (h - pad * 2) / spanY);
    const scale = baseScale * state.cadZoom;
    const offX = (w - spanX * scale) / 2 + state.cadPanX;
    const offY = (h - spanY * scale) / 2 + state.cadPanY;

    return {
      w,
      h,
      scale,
      toScreen(pt) {
        return [offX + (pt[0] - minX) * scale, h - (offY + (pt[1] - minY) * scale)];
      },
      toWorld(sx, sy) {
        return [(sx - offX) / scale + minX, (h - sy - offY) / scale + minY];
      },
    };
  }

  function drawCadCanvas() {
    const canvas = $('cadCanvas');
    if (!canvas || !state.lastAnalysis) return;
    const rect = canvas.parentElement.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;

    const dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.floor(rect.width * dpr) || canvas.height !== Math.floor(rect.height * dpr)) {
      canvas.width = Math.floor(rect.width * dpr);
      canvas.height = Math.floor(rect.height * dpr);
    }

    const ctx = canvas.getContext('2d');
    ctx.save();
    ctx.scale(dpr, dpr);
    const w = rect.width;
    const h = rect.height;

    ctx.fillStyle = '#050A15';
    ctx.fillRect(0, 0, w, h);

    const geom = state.lastAnalysis.geometry_result;
    const outerList = (state.lastAnalysis.outer_polygons_m && state.lastAnalysis.outer_polygons_m.length)
      ? state.lastAnalysis.outer_polygons_m
      : (geom.outer_polygons && geom.outer_polygons.length)
        ? geom.outer_polygons
        : (state.lastAnalysis.roof_coords_m && state.lastAnalysis.roof_coords_m.length ? [state.lastAnalysis.roof_coords_m] : []);
    if (!outerList.length) {
      ctx.restore();
      return;
    }

    const tf = getCadTransform(canvas, outerList.flat());
    const gridSteps = [1, 2, 5, 10, 20, 50, 100];
    const gridM = gridSteps.find((s) => s >= 45 / tf.scale) || 50;
    const gridPx = gridM * tf.scale;

    ctx.strokeStyle = 'rgba(148, 163, 184, 0.08)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = (tf.toScreen([0, 0])[0] % gridPx + gridPx) % gridPx; x < w; x += gridPx) {
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
    }
    for (let y = (tf.toScreen([0, 0])[1] % gridPx + gridPx) % gridPx; y < h; y += gridPx) {
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
    }
    ctx.stroke();

    function trace(pts) {
      ctx.beginPath();
      pts.forEach((pt, idx) => {
        const [sx, sy] = tf.toScreen(pt);
        if (idx === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      });
      ctx.closePath();
    }

    outerList.forEach((roofPts, pIdx) => {
      trace(roofPts);
      ctx.fillStyle = pIdx === 0 ? 'rgba(30, 41, 59, 0.55)' : 'rgba(15, 118, 110, 0.25)';
      ctx.fill();
      ctx.strokeStyle = '#F8FAFC';
      ctx.lineWidth = pIdx === 0 ? 2 : 1.5;
      ctx.stroke();

      ctx.font = '600 11px "JetBrains Mono", monospace';
      ctx.fillStyle = '#FBBF24';
      ctx.textAlign = 'center';
      for (let i = 0; i < roofPts.length; i++) {
        const p1 = roofPts[i];
        const p2 = roofPts[(i + 1) % roofPts.length];
        const lenM = Math.hypot(p2[0] - p1[0], p2[1] - p1[1]);
        if (lenM * tf.scale > 56) {
          const [sx1, sy1] = tf.toScreen(p1);
          const [sx2, sy2] = tf.toScreen(p2);
          ctx.fillText(`${lenM.toFixed(1)} m`, (sx1 + sx2) / 2, (sy1 + sy2) / 2 - 6);
        }
      }
    });

    const usableList = (geom.usable_polygons && geom.usable_polygons.length)
      ? geom.usable_polygons
      : (geom.usable_polygon_coords && geom.usable_polygon_coords.length ? [geom.usable_polygon_coords] : []);
    usableList.forEach((uRing) => {
      if (uRing.length >= 3) {
        trace(uRing);
        ctx.setLineDash([5, 4]);
        ctx.strokeStyle = '#34D399';
        ctx.lineWidth = 1.4;
        ctx.stroke();
        ctx.setLineDash([]);
      }
    });

    for (const obs of geom.obstacle_polygons || []) {
      if (obs.length >= 3) {
        trace(obs);
        ctx.fillStyle = 'rgba(239, 68, 68, 0.5)';
        ctx.fill();
        ctx.strokeStyle = '#FCA5A5';
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }
    }

    const panels = geom.panel_polygons || [];
    const drawStroke = panels.length <= 3000;
    ctx.fillStyle = 'rgba(37, 99, 235, 0.78)';
    ctx.strokeStyle = '#7DD3FC';
    ctx.lineWidth = panels.length > 600 ? 0.45 : 0.9;
    for (let i = 0; i < panels.length; i++) {
      trace(panels[i]);
      ctx.fill();
      if (drawStroke) ctx.stroke();
    }

    // Draw golden dashed roof ridge (mahya) line for triangular gable roofs
    if (geom.ridge_line && geom.ridge_line.length === 2) {
      ctx.save();
      const [rx1, ry1] = tf.toScreen(geom.ridge_line[0]);
      const [rx2, ry2] = tf.toScreen(geom.ridge_line[1]);
      ctx.strokeStyle = '#FBBF24';
      ctx.lineWidth = 2.2;
      ctx.setLineDash([7, 4]);
      ctx.beginPath();
      ctx.moveTo(rx1, ry1);
      ctx.lineTo(rx2, ry2);
      ctx.stroke();
      ctx.restore();
    }

    // AC Collector Cable Routes (dashed cyan)
    const routes = geom.cable_routes || [];
    if (routes.length > 0) {
      ctx.save();
      ctx.strokeStyle = '#22D3EE';
      ctx.lineWidth = 1.6;
      ctx.setLineDash([4, 3]);
      routes.forEach((r) => {
        if (r.length < 2) return;
        ctx.beginPath();
        r.forEach((pt, idx) => {
          const [sx, sy] = tf.toScreen(pt);
          if (idx === 0) ctx.moveTo(sx, sy);
          else ctx.lineTo(sx, sy);
        });
        ctx.stroke();
      });
      ctx.restore();
    }

    // Transformer Kiosk(s) (bright orange + TR kVA label)
    const trBoxes = geom.transformer_boxes || [];
    trBoxes.forEach((tb, idx) => {
      if (tb.length < 3) return;
      trace(tb);
      ctx.fillStyle = '#F97316';
      ctx.fill();
      ctx.strokeStyle = '#FFFBEB';
      ctx.lineWidth = 2;
      ctx.stroke();
      const cxM = (tb[0][0] + tb[2][0]) / 2;
      const cyM = (tb[0][1] + tb[2][1]) / 2;
      const [sx, sy] = tf.toScreen([cxM, cyM]);
      ctx.font = '700 10px "JetBrains Mono", monospace';
      ctx.fillStyle = '#FFFBEB';
      ctx.textAlign = 'center';
      const unitKva = geom.transformer_count > 0 ? Math.round(geom.transformer_kva / geom.transformer_count) : geom.transformer_kva;
      ctx.fillText(`TR${idx + 1} ${unitKva}kVA`, sx, sy - 8);
    });

    // String Inverter Stations (bright yellow squares)
    const invPos = geom.inverter_positions || [];
    invPos.forEach(([ix, iy]) => {
      const [sx, sy] = tf.toScreen([ix, iy]);
      ctx.fillStyle = '#FACC15';
      ctx.strokeStyle = '#0F172A';
      ctx.lineWidth = 1.2;
      ctx.fillRect(sx - 4.5, sy - 3.5, 9, 7);
      ctx.strokeRect(sx - 4.5, sy - 3.5, 9, 7);
    });

    ctx.restore();
  }

  function wireCadCanvas() {
    const canvas = $('cadCanvas');
    canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      state.cadZoom = Math.max(0.5, Math.min(6, state.cadZoom * (e.deltaY < 0 ? 1.14 : 0.88)));
      drawCadCanvas();
    }, { passive: false });

    canvas.addEventListener('mousedown', (e) => {
      state.isDraggingCad = true;
      state.dragStartX = e.clientX - state.cadPanX;
      state.dragStartY = e.clientY - state.cadPanY;
    });
    window.addEventListener('mouseup', () => { state.isDraggingCad = false; });
    canvas.addEventListener('mousemove', (e) => {
      const rect = canvas.getBoundingClientRect();
      if (state.isDraggingCad) {
        state.cadPanX = e.clientX - state.dragStartX;
        state.cadPanY = e.clientY - state.dragStartY;
        drawCadCanvas();
      }
      if (state.lastAnalysis && state.lastAnalysis.roof_coords_m) {
        const allOuter = (state.lastAnalysis.outer_polygons_m && state.lastAnalysis.outer_polygons_m.length)
          ? state.lastAnalysis.outer_polygons_m.flat()
          : state.lastAnalysis.roof_coords_m;
        const tf = getCadTransform(canvas, allOuter);
        const [wx, wy] = tf.toWorld(e.clientX - rect.left, e.clientY - rect.top);
        $('cadHoverCoords').textContent = `X: ${wx.toFixed(1)}m | Y: ${wy.toFixed(1)}m`;
      }
    });

    $('btnCadZoomIn').addEventListener('click', () => { state.cadZoom = Math.min(6, state.cadZoom * 1.25); drawCadCanvas(); });
    $('btnCadZoomOut').addEventListener('click', () => { state.cadZoom = Math.max(0.5, state.cadZoom / 1.25); drawCadCanvas(); });
    $('btnCadReset').addEventListener('click', () => { state.cadZoom = 1; state.cadPanX = 0; state.cadPanY = 0; drawCadCanvas(); });
  }

  // ── Automatic Electrical Single-Line Diagram (SLD — IEC 60617 SVG) ───
  function renderSingleLineDiagram(data) {
    const wrap = $('sldContainer');
    if (!wrap || !data || !data.geometry_result) return;
    const g = data.geometry_result;
    const bill = data.bill_data || {};
    const hasTr = (g.transformer_kva || 0) > 0;
    const mvKv = g.mv_voltage_kv || 34.5;
    const unitKva = g.transformer_count > 0 ? Math.round(g.transformer_kva / g.transformer_count) : 0;
    const trLine1 = hasTr ? `${g.transformer_count}×${unitKva.toLocaleString('tr-TR')} kVA` : 'AG Direkt';
    const trLine2 = hasTr ? `0.4 / ${mvKv} kV Dyn11` : '0.4 kV (≤50 kW)';
    const gridLabel = hasTr ? `EDAŞ / TEDAŞ ${mvKv} kV OG` : 'Tesis AG Ana Panosu';
    const invShort = (g.inverter_summary || 'String İnvertör').split('(')[0].trim();
    const enhNote = (g.enh_distance_m || 0) > 0 ? `  |  ENH: ${g.enh_distance_m} m (~$${Math.round(g.enh_estimated_usd || 0).toLocaleString('tr-TR')})` : '';

    if ($('sldSubtitle')) {
      $('sldSubtitle').textContent = `${bill.subscriber_name || 'GES Projesi'} • ${g.system_kwp.toLocaleString('tr-TR')} kWp DC / ${Math.round(g.inverter_kw_ac).toLocaleString('tr-TR')} kW AC • ${hasTr ? g.transformer_summary : 'AG Direkt Bağlantı'}`;
    }

    const svg = `
<svg id="sldSvg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 230" font-family="'Plus Jakarta Sans', -apple-system, sans-serif">
  <defs>
    <marker id="arrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#1D4ED8"/>
    </marker>
    <marker id="arrOrange" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#EA580C"/>
    </marker>
  </defs>

  <!-- Technical Frame -->
  <rect x="6" y="6" width="1028" height="218" rx="8" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.2"/>
  <text x="20" y="26" font-size="11" font-weight="800" fill="#0A1A36">SOLARAGENT AI — TEK HAT ŞEMASI (SLD) | ${g.system_kwp.toLocaleString('tr-TR')} kWp DC / ${Math.round(g.inverter_kw_ac).toLocaleString('tr-TR')} kW AC</text>
  <text x="1020" y="26" text-anchor="end" font-size="10" font-family="'JetBrains Mono', monospace" fill="#64748B">IEC 60617 • TEDAŞ ÖN PROJE</text>
  <line x1="16" y1="34" x2="1024" y2="34" stroke="#E2E8F0" stroke-width="1"/>

  <!-- 1. PV ARRAY BLOCK (DC) -->
  <rect x="24" y="58" width="168" height="104" rx="8" fill="#EFF6FF" stroke="#1D4ED8" stroke-width="1.8"/>
  <rect x="42" y="68" width="32" height="24" rx="2" fill="#1D4ED8" opacity="0.16" stroke="#1D4ED8" stroke-width="1.3"/>
  <line x1="58" y1="68" x2="58" y2="92" stroke="#1D4ED8" stroke-width="1"/>
  <line x1="42" y1="80" x2="74" y2="80" stroke="#1D4ED8" stroke-width="1"/>
  <text x="82" y="84" font-size="11.5" font-weight="800" fill="#0A1A36">PV DİZİLERİ</text>
  <text x="36" y="112" font-size="11" font-weight="700" fill="#1D4ED8">${g.panel_count.toLocaleString('tr-TR')} × ${g.panel_watt_p} Wp</text>
  <text x="36" y="128" font-size="10" fill="#334155">${g.system_kwp.toLocaleString('tr-TR')} kWp DC</text>
  <text x="36" y="144" font-size="9.5" font-family="'JetBrains Mono', monospace" fill="#475569">${g.string_count} Dizi • 1000–1500V DC</text>

  <!-- DC Bus Line + SPD/Fuse -->
  <line x1="192" y1="110" x2="292" y2="110" stroke="#1D4ED8" stroke-width="2.4" marker-end="url(#arrBlue)"/>
  <rect x="218" y="96" width="48" height="28" rx="4" fill="#FFFFFF" stroke="#1D4ED8" stroke-width="1.3"/>
  <text x="242" y="113" text-anchor="middle" font-size="9" font-weight="700" fill="#1D4ED8">DC SPD</text>
  <text x="242" y="140" text-anchor="middle" font-size="8.5" fill="#64748B">6 mm² Solar</text>

  <!-- 2. INVERTER BLOCK (DC -> AC) -->
  <rect x="296" y="58" width="174" height="104" rx="8" fill="#FEFCE8" stroke="#CA8A04" stroke-width="1.8"/>
  <rect x="312" y="68" width="28" height="24" rx="2" fill="#FEF08A" stroke="#CA8A04" stroke-width="1.3"/>
  <line x1="312" y1="92" x2="340" y2="68" stroke="#CA8A04" stroke-width="1.2"/>
  <text x="316" y="79" font-size="9" font-weight="800" fill="#854D0E">=</text>
  <text x="329" y="89" font-size="10" font-weight="800" fill="#854D0E">~</text>
  <text x="348" y="84" font-size="11.5" font-weight="800" fill="#0A1A36">İNVERTÖR</text>
  <text x="308" y="112" font-size="10.5" font-weight="700" fill="#854D0E">${invShort}</text>
  <text x="308" y="128" font-size="10" fill="#334155">${Math.round(g.inverter_kw_ac).toLocaleString('tr-TR')} kW AC (3~ 50Hz)</text>
  <text x="308" y="144" font-size="9.5" font-family="'JetBrains Mono', monospace" fill="#475569">0.4 kV • DC/AC: ${g.dc_ac_ratio || 1.18} • ${(g.lv_current_a || 0).toFixed(0)} A</text>

  <!-- AC Bus Line -> LV Panel -->
  <line x1="470" y1="110" x2="532" y2="110" stroke="#059669" stroke-width="2.4"/>
  <text x="501" y="100" text-anchor="middle" font-size="8.5" font-weight="700" fill="#059669">0.4 kV AC</text>

  <!-- 3. AG TOPLAMA PANOSU -->
  <rect x="534" y="64" width="144" height="92" rx="8" fill="#ECFDF5" stroke="#059669" stroke-width="1.8"/>
  <text x="606" y="85" text-anchor="middle" font-size="11" font-weight="800" fill="#065F46">AG TOPLAMA</text>
  <text x="606" y="103" text-anchor="middle" font-size="9.5" fill="#065F46">TMŞ / Açık Şalter</text>
  <text x="606" y="119" text-anchor="middle" font-size="9.5" fill="#065F46">AC Parafudr (Tip 1+2)</text>
  <text x="606" y="138" text-anchor="middle" font-size="9" font-family="'JetBrains Mono', monospace" fill="#047857">Çift Yönlü Sayaç</text>

  <!-- Line -> Transformer -->
  <line x1="678" y1="110" x2="734" y2="110" stroke="#EA580C" stroke-width="2.4" marker-end="url(#arrOrange)"/>

  <!-- 4. TRANSFORMER KIOSK (IEC Two-Winding Symbol) -->
  <rect x="738" y="58" width="150" height="104" rx="8" fill="${hasTr ? '#FFF7ED' : '#F1F5F9'}" stroke="${hasTr ? '#EA580C' : '#64748B'}" stroke-width="1.8"/>
  <circle cx="803" cy="84" r="12" fill="none" stroke="${hasTr ? '#EA580C' : '#64748B'}" stroke-width="2"/>
  <circle cx="821" cy="84" r="12" fill="none" stroke="${hasTr ? '#EA580C' : '#64748B'}" stroke-width="2"/>
  <text x="813" y="114" text-anchor="middle" font-size="11" font-weight="800" fill="#9A3412">${trLine1}</text>
  <text x="813" y="130" text-anchor="middle" font-size="9.5" fill="#7C2D12">${trLine2}</text>
  <text x="813" y="146" text-anchor="middle" font-size="8.6" font-family="'JetBrains Mono', monospace" fill="#9A3412">${hasTr ? `${(g.mv_cell_summary || '3× OG Hücre').split('(')[0].trim()} • ${(g.mv_current_a || 0).toFixed(1)} A` : 'Trafo Gerekmez'}</text>

  <!-- Line -> Utility Grid -->
  <line x1="888" y1="110" x2="930" y2="110" stroke="#EA580C" stroke-width="2.6" marker-end="url(#arrOrange)"/>

  <!-- 5. GRID CONNECTION -->
  <rect x="934" y="68" width="84" height="84" rx="8" fill="#0A1A36"/>
  <text x="976" y="99" text-anchor="middle" font-size="11" font-weight="800" fill="#FFB020">ŞEBEKE</text>
  <text x="976" y="116" text-anchor="middle" font-size="8.5" fill="#E2E8F0">${hasTr ? `${mvKv} kV OG` : '0.4 kV AG'}</text>
  <text x="976" y="132" text-anchor="middle" font-size="8" fill="#94A3B8">${hasTr ? 'EDAŞ / TEDAŞ' : 'Tesis Panosu'}</text>

  <!-- Bottom Notes Bar -->
  <text x="24" y="198" font-size="9.5" fill="#475569">
    Bağlantı: ${gridLabel}  |  Trafo: ${g.transformer_type_label || 'Standart'}${enhNote}  |  Topraklama: ≤ 2 Ω  |  IEC 62446-1 / TEDAŞ
  </text>
</svg>`;
    wrap.innerHTML = svg;
  }

  function downloadSldSvg() {
    const svgEl = $('sldSvg');
    if (!svgEl) return;
    const blob = new Blob([svgEl.outerHTML], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'solaragent_tek_hat_semasi_SLD.svg';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // ── Dark-Themed Chart.js Renderers ───────────────────────────────────
  function renderCharts(data) {
    if (typeof Chart === 'undefined') return;
    Chart.defaults.color = '#475569';

    const mCtx = $('monthlyChart').getContext('2d');
    if (state.monthlyChart) state.monthlyChart.destroy();
    state.monthlyChart = new Chart(mCtx, {
      type: 'bar',
      data: {
        labels: MONTHS_TR,
        datasets: [{
          label: 'Üretim (kWh)',
          data: data.monthly_production_kwh,
          backgroundColor: '#1D4ED8',
          borderRadius: 6,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, grid: { color: '#E2E8F0' } },
          x: { grid: { display: false } },
        },
      },
    });

    const cCtx = $('cashflowChart').getContext('2d');
    if (state.cashflowChart) state.cashflowChart.destroy();
    state.cashflowChart = new Chart(cCtx, {
      type: 'line',
      data: {
        labels: data.cashflow_25y.map((_, i) => `${i}. Yıl`),
        datasets: [{
          label: 'Net Nakit Akışı (TL)',
          data: data.cashflow_25y,
          borderColor: '#059669',
          backgroundColor: 'rgba(5, 150, 105, 0.14)',
          fill: true,
          tension: 0.25,
          pointRadius: 2.5,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { grid: { color: '#E2E8F0' } },
          x: { grid: { display: false }, ticks: { maxTicksLimit: 9 } },
        },
      },
    });
  }

  // ── 3D Sun Simulation Controls ───────────────────────────────────────
  function updateSunLabel(hourFloat) {
    const h = Math.floor(hourFloat);
    const m = Math.round((hourFloat - h) * 60);
    const padM = String(m).padStart(2, '0');
    let elev = 65.0;
    if (window.solarTwin3D) {
      elev = window.solarTwin3D.setSunHour(hourFloat);
    }
    $('sunHourLabel').textContent = `${String(h).padStart(2, '0')}:${padM} • Güneş Açısı: ${elev.toFixed(1)}°`;
  }

  function wire3DControls() {
    const slider = $('sunHourSlider');
    slider.addEventListener('input', () => updateSunLabel(parseFloat(slider.value)));

    document.querySelectorAll('#seasonPills .sn-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('#seasonPills .sn-btn').forEach((b) => b.classList.toggle('active', b === btn));
        if (window.solarTwin3D) {
          window.solarTwin3D.setSeason(btn.dataset.season);
          updateSunLabel(parseFloat(slider.value));
        }
      });
    });

    $('btnPlaySun').addEventListener('click', () => {
      state.sunPlaying = !state.sunPlaying;
      $('btnPlaySun').textContent = state.sunPlaying ? '⏸ Durdur' : '▶ Oynat';
      if (state.sunPlaying) {
        const stepSun = () => {
          if (!state.sunPlaying) return;
          let v = parseFloat(slider.value) + 0.045;
          if (v > 19) v = 6;
          slider.value = v.toFixed(2);
          updateSunLabel(v);
          state.sunAnimId = requestAnimationFrame(stepSun);
        };
        state.sunAnimId = requestAnimationFrame(stepSun);
      } else if (state.sunAnimId) {
        cancelAnimationFrame(state.sunAnimId);
      }
    });

    $('btn3dPerspective').addEventListener('click', () => window.solarTwin3D && window.solarTwin3D.setCameraPreset('perspective'));
    $('btn3dTop').addEventListener('click', () => window.solarTwin3D && window.solarTwin3D.setCameraPreset('top'));
    $('btn3dClose').addEventListener('click', () => window.solarTwin3D && window.solarTwin3D.setCameraPreset('close'));
    $('btn3dAutoRotate').addEventListener('click', (e) => {
      if (window.solarTwin3D) {
        const on = window.solarTwin3D.toggleAutoRotate();
        e.currentTarget.classList.toggle('active', on);
      }
    });
    if ($('btn3dTerrainExag')) {
      $('btn3dTerrainExag').addEventListener('click', (e) => {
        if (window.solarTwin3D) {
          const on = window.solarTwin3D.toggleTerrainExaggeration();
          e.currentTarget.classList.toggle('active', on);
        }
      });
    }
  }

  // ── Stage View Switcher ──────────────────────────────────────────────
  function switchStageView(viewId) {
    const apply = () => {
      document.querySelectorAll('.s-tab').forEach((btn) => {
        const active = btn.dataset.view === viewId;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-selected', String(active));
      });

      $('view3dStage').classList.toggle('hidden', viewId !== 'view3d');
      $('mapStage').classList.toggle('hidden', viewId !== 'map');
      $('cadStage').classList.toggle('hidden', viewId !== 'cad');
      $('financeStage').classList.toggle('hidden', viewId !== 'finance');
      $('logsStage').classList.toggle('hidden', viewId !== 'logs');

      setTimeout(() => {
        if (viewId === 'view3d' && window.solarTwin3D) window.solarTwin3D.resize();
        if (viewId === 'map' && state.map) {
          state.map.invalidateSize();
          renderMapPolygons(true);
        }
        if (viewId === 'cad') drawCadCanvas();
        if (viewId === 'finance' && state.lastAnalysis) renderCharts(state.lastAnalysis);
      }, 45);
    };

    if (document.startViewTransition) document.startViewTransition(apply);
    else apply();
  }

  // ── Mode Switcher & Pipeline Execution ───────────────────────────────
  function setInstallationMode(mode, updateDefaults = true) {
    state.installationType = mode;
    const isLand = mode === 'land_parcel';
    $('modeRooftop').classList.toggle('active', !isLand);
    $('modeLand').classList.toggle('active', isLand);
    $('marginFieldWrap').classList.toggle('hidden', isLand);
    $('setbackFieldWrap').classList.toggle('hidden', !isLand);
    $('alignEdgeWrap').classList.toggle('hidden', isLand);
    if ($('roofTypeWrap')) $('roofTypeWrap').classList.toggle('hidden', isLand);
    $('tableLayoutWrap').classList.toggle('hidden', !isLand);
    $('landRowGapWrap').classList.toggle('hidden', !isLand);
    $('roofRowGapWrap').classList.toggle('hidden', isLand);
    $('serviceGapWrap').classList.toggle('hidden', !isLand);
    if ($('btn3dTerrainExag')) $('btn3dTerrainExag').classList.toggle('hidden', !isLand);

    if (updateDefaults) {
      $('inpTilt').value = isLand ? '30' : '15';
      if (!$('chkAutoCapex').checked) {
        $('inpCapexPerKwp').value = isLand ? '740' : '700';
      }
    }
    renderMapPolygons(false);
  }

  function setAgentPillsState(running) {
    const pills = document.querySelectorAll('#pipelineSteps .a-pill');
    pills.forEach((p, idx) => {
      p.classList.remove('done', 'running');
      setTimeout(() => {
        p.classList.add(running ? 'running' : 'done');
      }, idx * 60);
    });
  }

  async function runAnalysis(switchTo3D = false) {
    if (!$('chkHitlConfirm').checked) return;
    const btn = $('btnRunAnalysis');
    btn.disabled = true;
    setAgentPillsState(true);

    const monthlyKwh = parseFloat($('inpMonthlyKwh').value) || 22000;
    const unitPrice = parseFloat($('inpUnitPrice').value) || 4.2;
    const autoCapex = $('chkAutoCapex').checked;
    const rawLandRowGap = $('inpLandRowGap').value.trim();
    const landRowGapVal = rawLandRowGap === '' ? null : (parseFloat(rawLandRowGap) || null);
    const panelWatt = state.customPanel ? (parseInt($('inpCustomWatt').value, 10) || 620) : state.panelWatt;
    const panelW = state.customPanel ? (parseFloat($('inpCustomW').value) || null) : null;
    const panelH = state.customPanel ? (parseFloat($('inpCustomH').value) || null) : null;

    const payload = {
      installation_type: state.installationType,
      latlon_outer: state.latlonOuter,
      latlon_extra: state.latlonExtra,
      merge_parcels: $('chkMergeParcels') ? $('chkMergeParcels').checked : true,
      latlon_obstacles: state.latlonObstacles,
      tilt_deg: parseFloat($('inpTilt').value) || 15,
      azimuth_deg: 0.0,
      align_to_roof_edge: $('chkAlignEdge').checked,
      roof_type: state.roofType || 'flat',
      roof_pitch_deg: parseFloat($('inpRoofPitch')?.value) || 18,
      gable_use_both_sides: $('chkGableBothSides') ? $('chkGableBothSides').checked : true,
      obstacle_margin_ratio: (parseFloat($('inpMargin').value) || 20) / 100.0,
      land_setback_m: parseFloat($('inpSetback').value) || 5.0,
      panel_watt_p: panelWatt,
      panel_width_m: panelW,
      panel_height_m: panelH,
      table_layout: state.tableLayout,
      land_row_gap_m: landRowGapVal,
      row_spacing_m: parseFloat($('inpRoofRowGap').value) || 0.50,
      col_spacing_m: (parseFloat($('inpColGapCm').value) || 5) / 100.0,
      service_gap_every: parseInt($('inpServiceEvery').value, 10) || 20,
      service_gap_m: Number.isNaN(parseFloat($('inpServiceGapM').value)) ? 1.5 : parseFloat($('inpServiceGapM').value),
      company_name: $('inpCompany').value.trim() || 'SolarAgent Mühendislik A.Ş.',
      custom_capex_usd_per_kwp: autoCapex ? null : (parseFloat($('inpCapexPerKwp').value) || null),
      extra_capex_usd: parseFloat($('inpExtraCapexUsd').value) || 0.0,
      discount_pct: state.discountPct || 0.0,
      target_dc_ac_ratio: parseFloat($('inpDcAcRatio')?.value) || 1.18,
      mv_voltage_kv: parseFloat($('selMvVoltage')?.value) || 34.5,
      transformer_type: $('selTrType')?.value || 'auto',
      enh_distance_m: parseFloat($('inpEnhDist')?.value) || 0.0,
      uploaded_bill_path: state.uploadedBillPath,
      bill_preset_id: state.activeBillPresetId || 'konya',
      bill_override: state.billDirty
        ? {
            subscriber_name: $('inpSubscriber').value.trim() || 'Müşteri Tesisi',
            city: $('inpCity').value.trim() || 'Konya',
            monthly_consumption_kwh: monthlyKwh,
            annual_consumption_kwh: monthlyKwh * 12,
            unit_price_tl: unitPrice,
            tariff_type: 'Sanayi / Ticarethane',
            billing_period: '2026-10',
            source: 'demo_fallback',
          }
        : null,
    };
    state.lastAnalyzePayload = payload;

    try {
      const resp = await fetch('/api/analyze', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || 'Analiz başarısız');

      state.lastAnalysis = data;
      window.__solarAgentContext = data;
      window.dispatchEvent(new CustomEvent('solaragent:analysis'));
      applyAnalysisResult(data);
      if (switchTo3D) {
        switchStageView('view3d');
        $('studioSection').scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    } catch (err) {
      $('executiveSummaryText').textContent = `Hata: ${err.message}`;
    } finally {
      btn.disabled = !$('chkHitlConfirm').checked;
      setAgentPillsState(false);
    }
  }

  function applyAnalysisResult(data) {
    const geom = data.geometry_result;
    const fin = data.financial_result;
    const bill = data.bill_data;
    const solar = data.solar_data;

    if (!state.billDirty) {
      $('inpSubscriber').value = bill.subscriber_name;
      $('inpCity').value = bill.city;
      $('inpMonthlyKwh').value = bill.monthly_consumption_kwh;
      $('inpUnitPrice').value = bill.unit_price_tl;
    }

    animateNumber($('kpiKwp'), geom.system_kwp, 2);
    animateNumber($('kpiSavings'), fin.annual_savings_tl, 0);
    animateNumber($('kpiPayback'), fin.payback_years, 2);
    animateNumber($('kpiCapexUsd'), fin.capex_usd, 0);

    const modeTxt = geom.installation_type === 'land_parcel'
      ? `Arazi ${geom.table_layout || '2P'}`
      : (geom.table_layout || 'Çatı GES');
    $('kpiModeChip').textContent = (geom.outer_polygons && geom.outer_polygons.length > 1)
      ? `${modeTxt} • ${geom.outer_polygons.length}P`
      : modeTxt;
    const gapNote = geom.installation_type === 'land_parcel' && geom.inter_row_gap_m ? ` • Ara: ${geom.inter_row_gap_m}m` : '';
    $('kpiPanelSub').textContent = `${geom.panel_count.toLocaleString('tr-TR')}×${geom.panel_watt_p}W | ${Math.round(geom.inverter_kw_ac).toLocaleString('tr-TR')} kW AC (DC/AC ${geom.dc_ac_ratio || 1.18})${gapNote}`;
    if (geom.installation_type === 'land_parcel' && geom.inter_row_gap_m) {
      $('inpLandRowGap').placeholder = `Oto (${geom.inter_row_gap_m}m)`;
    }
    if ($('tableLayoutHint') && geom.table_layout) {
      $('tableLayoutHint').textContent = geom.table_layout.startsWith('Oto')
        ? `Seçilen: ${geom.table_layout}`
        : `Manuel: ${geom.table_layout}`;
    }
    $('kpiSolarSource').textContent = solar.source === 'pvgis_api' ? 'PVGIS Canlı Uydu' : 'Bölgesel Güneş Modeli';
    $('kpiProdSub').textContent = `${Math.round(fin.annual_production_kwh).toLocaleString('tr-TR')} kWh/yıl (${solar.annual_kwh_per_kwp} kWh/kWp)`;
    $('kpiRoiSub').textContent = `25 Yıllık Getiri: %${fin.roi_25_year_percent.toLocaleString('tr-TR')}`;
    $('kpiStringsChip').textContent = `$${Math.round(fin.capex_usd_per_kwp)}/kWp`;
    const extraTxt = fin.extra_capex_usd > 0 ? ` (+$${Math.round(fin.extra_capex_usd).toLocaleString('tr-TR')} ek)` : '';
    $('kpiInverterSub').textContent = `${geom.inverter_summary}${extraTxt}`;
    if ($('capexTierBadge')) {
      $('capexTierBadge').textContent = `$${Math.round(fin.capex_usd_per_kwp)}/kWp • ${fin.pricing_tier_label || 'Oto'}`;
    }
    if ($('chkAutoCapex') && $('chkAutoCapex').checked) {
      $('inpCapexPerKwp').value = String(Math.round(fin.capex_usd_per_kwp));
    }

    // Transformer Engineering Summary + BoM Table
    const totalTrEnhUsd = (geom.transformer_estimated_usd || 0) + (geom.enh_estimated_usd || 0);
    state.lastTransformerUsd = totalTrEnhUsd;
    if ($('trSpecText')) {
      const trUsdTxt = geom.transformer_estimated_usd > 0
        ? ` • Köşk: ~$${Math.round(geom.transformer_estimated_usd).toLocaleString('tr-TR')}`
        : '';
      const enhUsdTxt = geom.enh_estimated_usd > 0
        ? ` • ENH (${geom.enh_distance_m}m): ~$${Math.round(geom.enh_estimated_usd).toLocaleString('tr-TR')}`
        : '';
      const currTxt = geom.lv_current_a > 0
        ? ` | AG: ${geom.lv_current_a} A / OG: ${geom.mv_current_a} A • ${geom.mv_cell_summary || ''}`
        : '';
      $('trSpecText').textContent = `${geom.transformer_summary || '—'}${trUsdTxt}${enhUsdTxt}${currTxt}`;
    }
    if ($('btnApplyTrBudget')) {
      $('btnApplyTrBudget').classList.toggle('hidden', !(totalTrEnhUsd > 0));
      $('btnApplyTrBudget').textContent = geom.enh_estimated_usd > 0 ? '+ Trafo & ENH Ekle' : '+ Bütçeye Ekle';
    }
    if ($('bomTableBody')) {
      const bom = geom.bom_summary || [];
      $('bomTableBody').innerHTML = bom
        .map((row) => `<tr><td><strong>${row.item}</strong></td><td>${row.spec}</td><td>${row.qty}</td></tr>`)
        .join('');
    }
    renderSingleLineDiagram(data);

    $('pipelineTiming').textContent = `Hesaplama süresi: ${data.elapsed_sec} sn`;
    $('executiveSummaryText').textContent = data.executive_summary;
    $('co2Badge').textContent = `Karbon Kazancı: ${fin.co2_offset_tons_per_year} ton CO₂/yıl`;

    // Populate Regional Solar Angle, Irradiation & Thermal Diagnostic Strip
    $('clCoords').textContent = `${solar.latitude.toFixed(3)}° K, ${solar.longitude.toFixed(3)}° D`;
    $('clAngles').textContent = `Yaz ${solar.summer_noon_angle_deg}° • Bahar ${solar.equinox_noon_angle_deg}° • Kış ${solar.winter_noon_angle_deg}°`;
    $('clIrrad').textContent = `${Math.round(solar.annual_irradiation_kwh_m2).toLocaleString('tr-TR')} kWh/m²/yıl (${solar.daily_irradiation_kwh_m2} kWh/gün)`;
    $('clTemp').textContent = `Ort. ${solar.avg_ambient_temp_c}°C • Isı Kaybı: %${solar.temp_loss_percent}`;
    $('clNoteText').textContent = solar.climate_note || '';
    const ter = data.terrain_data;
    if ($('clTerrainCell') && $('clTerrainVal')) {
      const hasTer = geom.installation_type === 'land_parcel' && ter && ter.grid_nx >= 2;
      $('clTerrainCell').classList.toggle('hidden', !hasTer);
      if (hasTer) {
        $('clTerrainVal').textContent = `Ort. %${ter.avg_slope_percent} (Maks %${ter.max_slope_percent}) • ${ter.aspect_label} • ${ter.min_elevation_m}–${ter.max_elevation_m}m`;
        if (ter.suitability_note) {
          $('clNoteText').textContent = `${solar.climate_note || ''} | Topoğrafya: ${ter.suitability_note}.`;
        }
      }
    }
    $('clOptTilt').textContent = `${solar.optimal_tilt_deg}°`;
    state.lastOptTilt = solar.optimal_tilt_deg;

    // Update top & bottom download links
    [$('btnDownloadDxf'), $('btnDownloadDxfBottom')].forEach((el) => { if (el) el.href = data.downloads.dxf_url; });
    [$('btnDownloadPdf'), $('btnDownloadPdfBottom')].forEach((el) => { if (el) el.href = data.downloads.pdf_url; });

    // Agent logs
    const logsEl = $('agentLogsList');
    logsEl.innerHTML = '';
    (data.logs || []).forEach((line, idx) => {
      const div = document.createElement('div');
      div.className = 'log-card-item';
      div.innerHTML = `<span class="log-badge">AJAN 0${idx + 1}</span><span>${line}</span>`;
      logsEl.appendChild(div);
    });

    // Update 3D Digital Twin & 2D CAD
    if (window.solarTwin3D) {
      window.solarTwin3D.updateSite(data);
      updateSunLabel(parseFloat($('sunHourSlider').value));
    } else {
      window.__pending3DSiteData = data;
    }

    state.cadZoom = 1;
    state.cadPanX = 0;
    state.cadPanY = 0;
    drawCadCanvas();
    renderCharts(data);
  }

  // ── Official Live TKGM Cascading Dropdowns & Parcel Handlers ─────────
  function showParcelBadge(meta, areaM2, labelPrefix = 'RESMİ TKGM TAPU KAYDI') {
    const badge = $('parcelMetaBadge');
    const donum = meta.donum || (areaM2 / 1000).toFixed(2);
    const vCount = meta.vertex_count ? ` • ${meta.vertex_count} Köşeli Gerçek Poligon` : '';
    const paftaStr = meta.pafta ? ` • Pafta: ${meta.pafta}` : '';
    badge.classList.remove('hidden');
    badge.innerHTML =
      `<strong>${labelPrefix}:</strong> ${meta.il || '—'} / ${meta.ilce || '—'} / ${meta.mahalle || '—'}<br/>` +
      `Ada: <strong>${meta.ada || '0'}</strong> • Parsel: <strong>${meta.parsel || '—'}</strong>${paftaStr}<br/>` +
      `Tapu Alanı: <strong>${areaM2.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} m² (${donum} Dönüm)</strong> • Nitelik: <strong>${meta.nitelik || 'Arsa/Tarla'}</strong>${vCount}`;
  }

  async function applyRealParcelResponse(data, badgeTitle, appendMode = false) {
    const m = data.metadata || {};
    const label = `${m.ada || '0'}/${m.parsel || '?'}`;
    const entry = {
      label,
      areaM2: data.gross_area_m2 || estimateLatLonAreaM2(data.latlon_coords),
      latlon: data.latlon_coords,
      meta: m,
    };

    if (appendMode) {
      // Seed current active parcel if user drew/loaded one before appending
      if (state.parcels.length === 0 && state.latlonOuter.length >= 3) {
        state.parcels.push({
          label: 'Mevcut',
          areaM2: estimateLatLonAreaM2(state.latlonOuter),
          latlon: state.latlonOuter,
          meta: {},
        });
      }
      const exists = state.parcels.some((p) => p.label === label && Math.abs(p.areaM2 - entry.areaM2) < 1);
      if (!exists) state.parcels.push(entry);
    } else {
      state.parcels = [entry];
      state.latlonObstacles = [];
    }
    syncParcelsToState();

    const totalArea = state.parcels.reduce((s, p) => s + (p.areaM2 || 0), 0);
    const nit = (m.nitelik || '').toLowerCase();
    if (!appendMode) {
      if (nit.includes('tarla') || nit.includes('arsa') || nit.includes('arazi') || nit.includes('mera') || nit.includes('bahçe') || totalArea > 2200) {
        setInstallationMode('land_parcel', true);
      } else {
        setInstallationMode('rooftop', true);
      }
    }

    if (m.il && m.il !== 'Belirtilmedi') {
      $('inpCity').value = m.il;
      state.billDirty = true;
    }

    if (state.parcels.length > 1) {
      const mergedMeta = {
        ...m,
        parsel: state.parcels.map((p) => p.label).join(' + '),
        donum: (totalArea / 1000).toFixed(2),
      };
      showParcelBadge(mergedMeta, totalArea, `BİRLEŞİK ${state.parcels.length} PARSEL`);
    } else {
      showParcelBadge(m, entry.areaM2, badgeTitle);
    }
    const elArea = $('liveAreaReadout');
    if (elArea) {
      const cnt = state.parcels.length > 1 ? ` • ${state.parcels.length} Parsel` : '';
      elArea.innerHTML = `Resmi Tapu Alanı: <strong>${totalArea.toLocaleString('tr-TR', { maximumFractionDigits: 1 })} m²</strong> (${(totalArea / 1000).toFixed(2)} dönüm${cnt})`;
    }

    renderMapPolygons(true);
    await runAnalysis(!appendMode);
  }

  async function initTkgmCascadingSelectors() {
    const selIl = $('selTapuIl');
    const selIlce = $('selTapuIlce');
    const selMah = $('selTapuMahalle');

    try {
      const r = await fetch('/api/tkgm/iller');
      if (!r.ok) throw new Error('TKGM bağlantı hatası');
      const iller = (await r.json()).items || [];
      selIl.innerHTML = '<option value="">İl Seçin...</option>';
      iller.forEach((it) => {
        const opt = document.createElement('option');
        opt.value = String(it.id);
        opt.dataset.name = it.name;
        opt.textContent = it.name;
        if (it.name.toLowerCase() === 'konya') opt.selected = true;
        selIl.appendChild(opt);
      });

      const loadIlceler = async (ilId, defaultIlceName = '') => {
        selIlce.innerHTML = '<option value="">Yükleniyor...</option>';
        selMah.innerHTML = '<option value="">Önce İlçe Seçin</option>';
        if (!ilId) return;
        const rIlce = await fetch(`/api/tkgm/ilceler/${ilId}`);
        const ilceler = (await rIlce.json()).items || [];
        selIlce.innerHTML = '<option value="">İlçe Seçin...</option>';
        let pickedIlceId = '';
        ilceler.forEach((it) => {
          const opt = document.createElement('option');
          opt.value = String(it.id);
          opt.dataset.name = it.name;
          opt.textContent = it.name;
          if (defaultIlceName && it.name.toLowerCase() === defaultIlceName.toLowerCase()) {
            opt.selected = true;
            pickedIlceId = String(it.id);
          }
          selIlce.appendChild(opt);
        });
        if (pickedIlceId) await loadMahalleler(pickedIlceId, 'Mezbaha(Fetih)');
      };

      const loadMahalleler = async (ilceId, defaultMahName = '') => {
        selMah.innerHTML = '<option value="">Yükleniyor...</option>';
        if (!ilceId) return;
        const rMah = await fetch(`/api/tkgm/mahalleler/${ilceId}`);
        const mahs = (await rMah.json()).items || [];
        selMah.innerHTML = '<option value="">Mahalle / Köy Seçin...</option>';
        mahs.forEach((it) => {
          const opt = document.createElement('option');
          opt.value = String(it.id);
          opt.dataset.name = it.name;
          opt.textContent = it.name;
          if (defaultMahName && it.name.toLowerCase() === defaultMahName.toLowerCase()) {
            opt.selected = true;
          }
          selMah.appendChild(opt);
        });
      };

      selIl.addEventListener('change', () => loadIlceler(selIl.value));
      selIlce.addEventListener('change', () => loadMahalleler(selIlce.value));

      if (selIl.value) await loadIlceler(selIl.value, 'Karatay');
    } catch {
      selIl.innerHTML = '<option value="">Çevrimdışı (PDF/Örnek Kullanın)</option>';
    }
  }

  async function handleParcelUpload(file) {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const resp = await fetch('/api/parse-parcel', { method: 'POST', body: fd });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || 'Dosya okunamadı');
      await applyRealParcelResponse(data, `TKGM PARSEL DOSYASI (${file.name})`);
    } catch (err) {
      alert(`Parsel okuma hatası: ${err.message}`);
    }
  }

  async function handleAdaParselLookup(appendMode = false) {
    const mahId = parseInt($('selTapuMahalle').value, 10);
    const ada = $('inpTapuAda').value.trim() || '0';
    const rawParsel = $('inpTapuParsel').value.trim();

    if (!mahId || !rawParsel) {
      alert('Lütfen listeden İl, İlçe, Mahalle seçin ve Parsel numarasını girin.');
      return;
    }

    // Support multiple parcel numbers in one box: e.g. "10+12", "87, 88", "87 88"
    const parcelList = rawParsel
      .split(/[\s,+;\/]+/)
      .map((s) => s.trim())
      .filter((s) => s.length > 0);

    const btn = appendMode ? $('btnAddAdaParsel') : $('btnApplyAdaParsel');
    const origTxt = btn.textContent;
    btn.disabled = true;
    btn.textContent = parcelList.length > 1 ? `${parcelList.length} Parsel Sorgulanıyor...` : 'Sorgulanıyor...';
    const failed = [];
    let fetchedAny = false;
    try {
      for (let i = 0; i < parcelList.length; i++) {
        const pNo = parcelList[i];
        const isAppend = appendMode || i > 0;
        const resp = await fetch('/api/lookup-parcel', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mahalle_id: mahId, ada, parsel: pNo }),
        });
        const data = await resp.json();
        if (!resp.ok) {
          failed.push(`${ada}/${pNo} (${data.detail || 'Bulunamadı'})`);
          continue;
        }
        fetchedAny = true;
        await applyRealParcelResponse(
          data,
          isAppend ? 'EKLENEN TKGM PARSELİ' : 'CANLI TKGM SORGUSU',
          isAppend
        );
      }
      if (failed.length > 0) {
        alert(
          (fetchedAny ? 'Bazı parseller eklendi ancak şu parseller TKGM kaydında bulunamadı:\n' : 'TKGM Sorgu Uyarısı:\n') +
          failed.join('\n')
        );
      }
    } catch (err) {
      alert(`TKGM Sorgu Uyarısı: ${err.message}`);
    } finally {
      btn.disabled = false;
      btn.textContent = origTxt;
    }
  }

  async function handleBillUpload(file) {
    if (!file) return;
    $('billUploadTitle').textContent = `Okunuyor: ${file.name}...`;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const resp = await fetch('/api/parse-bill', { method: 'POST', body: fd });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || 'Fatura okunamadı');

      state.uploadedBillPath = data.uploaded_bill_path;
      state.billDirty = false;
      const b = data.bill_data;
      $('inpSubscriber').value = b.subscriber_name;
      $('inpCity').value = b.city;
      $('inpMonthlyKwh').value = b.monthly_consumption_kwh;
      $('inpUnitPrice').value = b.unit_price_tl;
      $('billUploadTitle').textContent = `Yüklendi: ${file.name}`;

      if (data.preview_data_url) {
        $('dialogBillImage').src = data.preview_data_url;
      } else if (file.type.startsWith('image/')) {
        $('dialogBillImage').src = URL.createObjectURL(file);
      }
      await runAnalysis(false);
    } catch (err) {
      $('billUploadTitle').textContent = 'Elektrik Faturası Yükle (PDF / PNG / JPG)';
      alert(`Fatura okuma hatası: ${err.message}`);
    }
  }

  function wireDropzone(zoneEl, inputEl, cb) {
    inputEl.addEventListener('change', () => { if (inputEl.files && inputEl.files[0]) cb(inputEl.files[0]); });
    ['dragenter', 'dragover'].forEach((ev) => zoneEl.addEventListener(ev, (e) => { e.preventDefault(); zoneEl.classList.add('dragover'); }));
    ['dragleave', 'drop'].forEach((ev) => zoneEl.addEventListener(ev, (e) => { e.preventDefault(); zoneEl.classList.remove('dragover'); }));
    zoneEl.addEventListener('drop', (e) => { if (e.dataTransfer && e.dataTransfer.files[0]) cb(e.dataTransfer.files[0]); });
  }

  function loadScenario(sc) {
    state.loadedProjectId = null;
    state.loadedProjectCode = '';
    state.discountPct = 0.0;
    state.activeBillPresetId = sc.bill_preset_id || 'konya';
    state.uploadedBillPath = null;
    state.billDirty = false;
    $('dialogBillImage').src = sc.bill_image_url || '/assets/sample_bills/konya_tekstil_fatura.png';
    $('billUploadTitle').textContent = 'Elektrik Faturası Yükle (PDF / PNG / JPG)';

    state.panelWatt = sc.panel_watt_p || 550;
    document.querySelectorAll('#panelWattGroup .w-pill').forEach((b) => {
      b.classList.toggle('active', parseInt(b.dataset.watt, 10) === state.panelWatt);
    });

    state.parcels = [];
    renderParcelChips();
    state.latlonOuter = sc.latlon_outer.map((p) => [p[0], p[1]]);
    state.latlonExtra = [];
    state.latlonObstacles = (sc.latlon_obstacles || []).map((o) => o.map((p) => [p[0], p[1]]));

    setInstallationMode(sc.installation_type, true);
    if (sc.tilt_deg) $('inpTilt').value = String(sc.tilt_deg);

    if (sc.parcel_meta) {
      showParcelBadge(sc.parcel_meta, estimateLatLonAreaM2(state.latlonOuter), 'ÖRNEK TKGM PARSEL');
    } else {
      $('parcelMetaBadge').classList.add('hidden');
    }

    renderMapPolygons(true);
    runAnalysis(false);
  }

  // ── B2B SaaS Auth, Role Policy & CRM Project Save/Load ───────────────
  function applyAuthAndSettingsUI() {
    const pill = $('btnStudioAuthPill');
    const cs = state.companySettings;
    if (cs) {
      if (cs.company_name && $('inpCompany')) {
        $('inpCompany').value = cs.company_name;
      }
      if (Array.isArray(cs.panel_options) && cs.panel_options.length > 0) {
        const enabledSet = new Set(cs.panel_options.map(Number));
        document.querySelectorAll('#panelWattGroup .w-pill').forEach((b) => {
          const w = parseInt(b.dataset.watt, 10);
          b.classList.toggle('hidden', !enabledSet.has(w));
        });
      }
    }

    if (state.authUser) {
      const roleShort = state.authUser.role === 'admin' ? 'Admin' : (state.authUser.role === 'engineer' ? 'Mühendis' : 'Satış');
      const firstName = (state.authUser.full_name || '').split(' ')[0];
      if (pill) pill.textContent = `${roleShort} • ${firstName} ↗`;

      // Enforce Sales role pricing guardrails in Studio UI
      const isSales = state.authUser.role === 'sales';
      if ($('chkAutoCapex')) {
        if (isSales) {
          $('chkAutoCapex').checked = true;
          $('chkAutoCapex').disabled = true;
          $('inpCapexPerKwp').disabled = true;
        } else {
          $('chkAutoCapex').disabled = false;
        }
      }
    } else if (pill) {
      pill.textContent = 'Kurumsal Giriş';
    }
  }

  async function refreshSessionInStudio() {
    try {
      const r = await fetch('/api/auth/me', { headers: authHeaders() });
      if (!r.ok) return;
      const d = await r.json();
      state.authUser = d.authenticated ? d.user : null;
      state.companySettings = d.company_settings || state.companySettings;
      applyAuthAndSettingsUI();
    } catch {
      // ignore offline
    }
  }

  async function restoreSavedProjectById(projectId) {
    try {
      const r = await fetch(`/api/projects/${projectId}`, { headers: authHeaders() });
      const d = await r.json().catch(() => ({}));
      if (r.status === 401) {
        state.pendingOpenProjectId = projectId;
        $('studioLoginDialog').showModal();
        showStudioToast('Kayıtlı projeyi açmak için giriş yapın');
        return false;
      }
      if (!r.ok || !d.project) throw new Error(d.detail || 'Proje yüklenemedi');

      const proj = d.project;
      const req = proj.request_payload || {};
      state.loadedProjectId = proj.id;
      state.loadedProjectCode = proj.project_code;
      state.discountPct = proj.discount_pct || 0.0;

      state.parcels = [];
      renderParcelChips();
      state.latlonOuter = (req.latlon_outer || []).map((p) => [p[0], p[1]]);
      state.latlonExtra = (req.latlon_extra || []).map((poly) => poly.map((p) => [p[0], p[1]]));
      state.latlonObstacles = (req.latlon_obstacles || []).map((o) => o.map((p) => [p[0], p[1]]));

      setInstallationMode(req.installation_type || proj.installation_type || 'rooftop', false);
      if (req.tilt_deg) $('inpTilt').value = String(req.tilt_deg);
      if (req.land_setback_m) $('inpSetback').value = String(req.land_setback_m);
      if (req.panel_watt_p) {
        state.panelWatt = req.panel_watt_p;
        document.querySelectorAll('#panelWattGroup .w-pill').forEach((b) => {
          b.classList.toggle('active', parseInt(b.dataset.watt, 10) === state.panelWatt);
        });
      }
      if (req.roof_type) {
        state.roofType = req.roof_type;
        document.querySelectorAll('#roofTypeGroup .w-pill').forEach((b) => {
          b.classList.toggle('active', b.dataset.rooftype === state.roofType);
        });
        $('roofPitchBox').classList.toggle('hidden', state.roofType === 'flat');
        $('gableBothWrap').classList.toggle('hidden', state.roofType !== 'gable');
      }
      if (req.roof_pitch_deg) $('inpRoofPitch').value = String(req.roof_pitch_deg);
      if (typeof req.gable_use_both_sides === 'boolean') $('chkGableBothSides').checked = req.gable_use_both_sides;
      if (req.table_layout) {
        state.tableLayout = req.table_layout;
        document.querySelectorAll('#tableLayoutGroup .w-pill').forEach((b) => {
          b.classList.toggle('active', b.dataset.layout === state.tableLayout);
        });
      }

      if (req.bill_override) {
        $('inpSubscriber').value = req.bill_override.subscriber_name || proj.customer_name;
        $('inpCity').value = req.bill_override.city || proj.city;
        $('inpMonthlyKwh').value = req.bill_override.monthly_consumption_kwh || 22000;
        $('inpUnitPrice').value = req.bill_override.unit_price_tl || 4.2;
        state.billDirty = true;
      } else {
        state.activeBillPresetId = req.bill_preset_id || 'konya';
        $('inpSubscriber').value = proj.customer_name;
        $('inpCity').value = proj.city;
        state.billDirty = false;
      }

      renderMapPolygons(true);
      await runAnalysis(false);
      showStudioToast(`${proj.project_code} yüklendi: ${proj.title}`);
      return true;
    } catch (err) {
      showStudioToast(err.message);
      return false;
    }
  }

  function wireSaaSModals() {
    const loginDlg = $('studioLoginDialog');
    const saveDlg = $('saveProjectDialog');

    $('btnStudioAuthPill').addEventListener('click', () => {
      if (state.authUser) {
        window.location.href = '/admin.html';
      } else {
        $('stLoginErr').classList.add('hidden');
        loginDlg.showModal();
      }
    });
    $('btnCloseLoginDlg').addEventListener('click', () => loginDlg.close());

    const doStudioLogin = async (email, password) => {
      $('stLoginErr').classList.add('hidden');
      try {
        const r = await fetch('/api/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password }),
        });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(d.detail || 'Giriş başarısız');
        state.authToken = d.token;
        localStorage.setItem(TOKEN_KEY, d.token);
        state.authUser = d.user;
        state.companySettings = d.company_settings;
        applyAuthAndSettingsUI();
        loginDlg.close();
        showStudioToast(`Giriş yapıldı: ${d.user.full_name} (${d.user.role_label})`);

        if (state.pendingOpenProjectId) {
          const pid = state.pendingOpenProjectId;
          state.pendingOpenProjectId = null;
          await restoreSavedProjectById(pid);
        }
      } catch (err) {
        $('stLoginErr').textContent = err.message;
        $('stLoginErr').classList.remove('hidden');
      }
    };

    $('studioLoginForm').addEventListener('submit', (e) => {
      e.preventDefault();
      doStudioLogin($('stLoginEmail').value.trim(), $('stLoginPassword').value);
    });
    document.querySelectorAll('.st-qrole').forEach((btn) => {
      btn.addEventListener('click', () => {
        $('stLoginEmail').value = btn.dataset.email;
        $('stLoginPassword').value = btn.dataset.pw;
        doStudioLogin(btn.dataset.email, btn.dataset.pw);
      });
    });

    // Save Project Button -> open save dialog (or login dialog first if guest)
    $('btnOpenSaveProject').addEventListener('click', () => {
      if (!state.authUser) {
        showStudioToast('Projeyi kaydetmek için önce giriş yapın');
        loginDlg.showModal();
        return;
      }
      if (!state.lastAnalysis) {
        showStudioToast('Önce saha analizini hesaplayın');
        return;
      }
      const g = state.lastAnalysis.geometry_result;
      const f = state.lastAnalysis.financial_result;
      const b = state.lastAnalysis.bill_data;
      const pLabel = state.parcels.length > 0 ? state.parcels.map((p) => p.label).join(' + ') : '';
      const modeName = g.installation_type === 'land_parcel' ? 'Arazi GES' : 'Çatı GES';

      $('saveDlgHeading').textContent = state.loadedProjectId
        ? `Projeyi Güncelle (${state.loadedProjectCode})`
        : 'Projeyi CRM Arşivine Kaydet';
      if (!$('svProjTitle').value || !state.loadedProjectId) {
        $('svProjTitle').value = `${$('inpCity').value || b.city} ${pLabel ? pLabel + ' ' : ''}${modeName} (${g.system_kwp} kWp)`;
      }
      $('svProjCustomer').value = $('inpSubscriber').value || b.subscriber_name;
      $('svProjDiscount').value = String(state.discountPct || 0);

      const updatePill = () => {
        const disc = Math.max(0, Math.min(40, parseFloat($('svProjDiscount').value) || 0));
        const base = (f.base_capex_usd || f.capex_usd) + (f.extra_capex_usd || 0);
        const net = Math.round(base * (1 - disc / 100));
        $('svProjSummaryPill').textContent = `${g.system_kwp} kWp • $${net.toLocaleString('tr-TR')}`;
      };
      $('svProjDiscount').oninput = updatePill;
      updatePill();

      $('svProjErr').classList.add('hidden');
      saveDlg.showModal();
    });
    $('btnCloseSaveDlg').addEventListener('click', () => saveDlg.close());

    $('saveProjectForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      $('svProjErr').classList.add('hidden');
      const pLabel = state.parcels.length > 0 ? state.parcels.map((p) => p.label).join(' + ') : '';
      const disc = parseFloat($('svProjDiscount').value) || 0;
      const body = {
        title: $('svProjTitle').value.trim(),
        customer_name: $('svProjCustomer').value.trim(),
        city: $('inpCity').value.trim() || 'Konya',
        parcel_label: pLabel,
        status: $('svProjStatus').value,
        discount_pct: disc,
        notes: $('svProjNotes').value.trim(),
        request_payload: { ...(state.lastAnalyzePayload || {}), discount_pct: disc },
        result_summary: state.lastAnalysis || {},
      };
      const isUpdate = Boolean(state.loadedProjectId);
      const url = isUpdate ? `/api/projects/${state.loadedProjectId}` : '/api/projects';
      const method = isUpdate ? 'PUT' : 'POST';

      try {
        const r = await fetch(url, {
          method,
          headers: authHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify(body),
        });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(d.detail || 'Kayıt başarısız');

        state.loadedProjectId = d.project.id;
        state.loadedProjectCode = d.project.project_code;
        state.discountPct = disc;
        saveDlg.close();
        showStudioToast(`Kaydedildi: ${d.project.project_code} — ${d.project.title}`);
        if (disc > 0) await runAnalysis(false);
      } catch (err) {
        $('svProjErr').textContent = err.message;
        $('svProjErr').classList.remove('hidden');
      }
    });
  }

  // ── Boot Application ─────────────────────────────────────────────────
  async function boot() {
    initMap();
    initTkgmCascadingSelectors();
    wireSmartGeocoder();
    wireCadCanvas();
    wire3DControls();
    wireSaaSModals();
    await refreshSessionInStudio();

    // Left Dock 3-Step Tabs (1. Saha & TKGM | 2. Fatura | 3. Mühendislik)
    document.querySelectorAll('#dockStepTabs .dock-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        const tab = btn.dataset.docktab;
        document.querySelectorAll('#dockStepTabs .dock-tab').forEach((b) => {
          const act = b === btn;
          b.classList.toggle('active', act);
          b.setAttribute('aria-selected', String(act));
        });
        $('dockPaneSite').classList.toggle('hidden', tab !== 'site');
        $('dockPaneBill').classList.toggle('hidden', tab !== 'bill');
        $('dockPaneEng').classList.toggle('hidden', tab !== 'eng');
      });
    });

    // Card 1 sub-tabs (Address / TKGM PDF / Ada-Parsel)
    document.querySelectorAll('#siteInputTabs .m-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        const t = btn.dataset.sitetab;
        document.querySelectorAll('#siteInputTabs .m-tab').forEach((b) => b.classList.toggle('active', b === btn));
        $('paneAddress').classList.toggle('hidden', t !== 'address');
        $('panePdf').classList.toggle('hidden', t !== 'pdf');
        $('paneAdaParsel').classList.toggle('hidden', t !== 'adaparsel');
      });
    });

    $('btnApplyAdaParsel').addEventListener('click', () => handleAdaParselLookup(false));
    $('btnAddAdaParsel').addEventListener('click', () => handleAdaParselLookup(true));
    $('btnClearParcels').addEventListener('click', () => {
      if (state.parcels.length > 0) {
        state.parcels = [state.parcels[0]];
        syncParcelsToState();
        renderMapPolygons(true);
        runAnalysis(false);
      }
    });
    $('chkMergeParcels').addEventListener('change', () => {
      if (state.latlonOuter.length >= 3) runAnalysis(false);
    });
    $('btnApplyOptTilt').addEventListener('click', () => {
      if (state.lastOptTilt) {
        $('inpTilt').value = String(state.lastOptTilt);
        runAnalysis(false);
      }
    });

    // Mode tiles
    $('modeRooftop').addEventListener('click', () => { setInstallationMode('rooftop', true); runAnalysis(false); });
    $('modeLand').addEventListener('click', () => { setInstallationMode('land_parcel', true); runAnalysis(false); });

    // Panel Wattage pills + Custom Panel toggle
    document.querySelectorAll('#panelWattGroup .w-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.customPanel = false;
        $('customPanelBox').classList.add('hidden');
        $('btnToggleCustomPanel').classList.remove('active');
        $('btnToggleCustomPanel').textContent = 'Özel Ölçü';
        state.panelWatt = parseInt(btn.dataset.watt, 10);
        document.querySelectorAll('#panelWattGroup .w-pill').forEach((b) => b.classList.toggle('active', b === btn));
        runAnalysis(false);
      });
    });
    $('btnToggleCustomPanel').addEventListener('click', () => {
      state.customPanel = !state.customPanel;
      $('customPanelBox').classList.toggle('hidden', !state.customPanel);
      $('btnToggleCustomPanel').classList.toggle('active', state.customPanel);
      $('btnToggleCustomPanel').textContent = state.customPanel ? 'Özel Ölçü ✓' : 'Özel Ölçü';
      if (state.customPanel) {
        document.querySelectorAll('#panelWattGroup .w-pill').forEach((b) => b.classList.remove('active'));
        $('inpCustomWatt').focus();
      }
    });
    $('btnApplyCustomPanel').addEventListener('click', () => {
      state.customPanel = true;
      runAnalysis(false);
    });
    ['inpCustomWatt', 'inpCustomW', 'inpCustomH'].forEach((id) => {
      $(id).addEventListener('change', () => {
        if (state.customPanel) runAnalysis(false);
      });
    });

    // Apply estimated transformer kiosk cost into Extra CAPEX budget
    $('btnApplyTrBudget').addEventListener('click', () => {
      if (state.lastTransformerUsd > 0) {
        $('inpExtraCapexUsd').value = String(Math.round(state.lastTransformerUsd));
        runAnalysis(false);
      }
    });
    if ($('btnDownloadSld')) {
      $('btnDownloadSld').addEventListener('click', downloadSldSvg);
    }
    if ($('btnDownloadSldBottom')) {
      $('btnDownloadSldBottom').addEventListener('click', downloadSldSvg);
    }

    // Rooftop Type selector (Flat / Gable Triangular / Shed)
    document.querySelectorAll('#roofTypeGroup .w-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.roofType = btn.dataset.rooftype;
        document.querySelectorAll('#roofTypeGroup .w-pill').forEach((b) => b.classList.toggle('active', b === btn));
        const isPitched = state.roofType !== 'flat';
        $('roofPitchBox').classList.toggle('hidden', !isPitched);
        $('gableBothWrap').classList.toggle('hidden', state.roofType !== 'gable');
        if (isPitched) $('inpTilt').value = $('inpRoofPitch').value;
        runAnalysis(false);
      });
    });
    $('inpRoofPitch').addEventListener('change', () => {
      if (state.roofType !== 'flat') {
        $('inpTilt').value = $('inpRoofPitch').value;
        runAnalysis(false);
      }
    });
    $('chkGableBothSides').addEventListener('change', () => {
      if (state.roofType === 'gable') runAnalysis(false);
    });

    // Land Table Layout pills (AUTO / 2P / 1P / 2L)
    document.querySelectorAll('#tableLayoutGroup .w-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.tableLayout = btn.dataset.layout;
        document.querySelectorAll('#tableLayoutGroup .w-pill').forEach((b) => b.classList.toggle('active', b === btn));
        runAnalysis(false);
      });
    });

    // Auto scale pricing toggle
    $('chkAutoCapex').addEventListener('change', (e) => {
      $('inpCapexPerKwp').disabled = e.target.checked;
      runAnalysis(false);
    });

    ['inpSubscriber', 'inpCity', 'inpMonthlyKwh', 'inpUnitPrice'].forEach((id) => {
      $(id).addEventListener('input', () => { state.billDirty = true; });
    });

    $('chkHitlConfirm').addEventListener('change', (e) => {
      $('btnRunAnalysis').disabled = !e.target.checked;
    });
    $('btnRunAnalysis').addEventListener('click', () => runAnalysis(true));

    // Map Draw Buttons & Satellite Layer Switcher
    $('btnClickTkgmParcel').addEventListener('click', () => startDrawing('tkgm_pick', false));
    $('btnClickAddTkgmParcel').addEventListener('click', () => startDrawing('tkgm_pick', true));
    $('btnDrawOuter').addEventListener('click', () => startDrawing('outer'));
    $('btnDrawObstacle').addEventListener('click', () => startDrawing('obstacle'));
    $('btnFinishDraw').addEventListener('click', finishDrawing);
    $('btnClearObstacles').addEventListener('click', () => {
      state.latlonObstacles = [];
      renderMapPolygons(false);
      runAnalysis(false);
    });
    $('btnToggleMapLayer').addEventListener('click', () => {
      if (!state.map || !state.baseLayers.google || !state.baseLayers.esri) return;
      if (state.mapLayerKey === 'google') {
        state.map.removeLayer(state.baseLayers.google);
        state.baseLayers.esri.addTo(state.map);
        state.mapLayerKey = 'esri';
        $('btnToggleMapLayer').textContent = 'Uydu: Esri';
      } else {
        state.map.removeLayer(state.baseLayers.esri);
        state.baseLayers.google.addTo(state.map);
        state.mapLayerKey = 'google';
        $('btnToggleMapLayer').textContent = 'Uydu: Google';
      }
    });

    // Stage View Tabs
    document.querySelectorAll('.s-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchStageView(btn.dataset.view));
    });

    // Dropzones
    wireDropzone($('parcelDropzone'), $('parcelFileInput'), handleParcelUpload);
    wireDropzone($('billDropzone'), $('billFileInput'), handleBillUpload);

    // Bill Modal
    const dlg = $('billPreviewDialog');
    $('btnPreviewBill').addEventListener('click', () => dlg.showModal());
    $('btnCloseDialog').addEventListener('click', () => dlg.close());
    dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });

    // Load presets into subtle dropdown & boot first scenario
    const resp = await fetch('/api/presets');
    const data = await resp.json();
    state.scenarios = data.scenarios || [];
    if (data.company_settings) {
      state.companySettings = data.company_settings;
      applyAuthAndSettingsUI();
    }
    const sel = $('demoScenarioSelect');
    state.scenarios.forEach((sc, idx) => {
      const opt = document.createElement('option');
      opt.value = sc.id;
      opt.textContent = sc.label;
      if (idx === 0) opt.selected = true;
      sel.appendChild(opt);
    });
    sel.addEventListener('change', () => {
      const found = state.scenarios.find((s) => s.id === sel.value);
      if (found) loadScenario(found);
    });

    // Deep-link query parameters from Corporate Landing Page (index.html) or CRM Portal (admin.html)
    const qs = new URLSearchParams(window.location.search);
    const qProjId = qs.get('project_id');
    const qDemo = qs.get('demo');
    const qMode = qs.get('mode');
    const qLoc = qs.get('q');
    const qKwh = qs.get('kwh');

    if (qProjId && /^\d+$/.test(qProjId)) {
      const ok = await restoreSavedProjectById(parseInt(qProjId, 10));
      if (ok) return;
    }

    let initialScenario = state.scenarios[0];
    if (qDemo) {
      const found = state.scenarios.find((s) => s.id === qDemo);
      if (found) initialScenario = found;
    } else if (qMode === 'land_parcel') {
      const landSc = state.scenarios.find((s) => s.installation_type === 'land_parcel');
      if (landSc) initialScenario = landSc;
    }

    if (initialScenario) {
      sel.value = initialScenario.id;
      loadScenario(initialScenario);
    }

    if (qKwh && !Number.isNaN(parseFloat(qKwh))) {
      $('inpMonthlyKwh').value = qKwh;
      state.billDirty = true;
      runAnalysis(false);
    }

    if (qLoc && qLoc.trim().length >= 2) {
      $('inpSmartAddress').value = qLoc.trim();
      const items = await fetchGeocodeResults(qLoc.trim());
      if (items.length > 0) {
        flyToAddressResult(items[0]);
      }
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
