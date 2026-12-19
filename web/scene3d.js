/* SolarAgent AI — Real-Time Interactive Three.js 3D Solar Digital Twin */

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

function createSolarCellTexture() {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 512;
  const ctx = c.getContext('2d');

  // Deep monocrystalline silicon base
  const grad = ctx.createLinearGradient(0, 0, 256, 512);
  grad.addColorStop(0, '#0B1E47');
  grad.addColorStop(0.5, '#13316E');
  grad.addColorStop(1, '#09193A');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 256, 512);

  // Silver frame border
  ctx.strokeStyle = '#CBD5E1';
  ctx.lineWidth = 10;
  ctx.strokeRect(5, 5, 246, 502);

  // 6x12 solar cell matrix
  ctx.strokeStyle = 'rgba(147, 197, 253, 0.32)';
  ctx.lineWidth = 1.5;
  const cols = 6;
  const rows = 12;
  const cw = 236 / cols;
  const ch = 492 / rows;

  for (let i = 1; i < cols; i++) {
    const x = 10 + i * cw;
    ctx.beginPath();
    ctx.moveTo(x, 10);
    ctx.lineTo(x, 502);
    ctx.stroke();
  }
  for (let j = 1; j < rows; j++) {
    const y = 10 + j * ch;
    ctx.beginPath();
    ctx.moveTo(10, y);
    ctx.lineTo(246, y);
    ctx.stroke();
  }

  const tex = new THREE.CanvasTexture(c);
  tex.anisotropy = 4;
  return tex;
}

class SolarDigitalTwin3D {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    if (!this.container) return;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color('#050A15');
    this.scene.fog = new THREE.FogExp2('#050A15', 0.0022);

    const w = this.container.clientWidth || 900;
    const h = this.container.clientHeight || 560;

    this.camera = new THREE.PerspectiveCamera(42, w / h, 0.5, 2200);
    this.camera.position.set(55, 48, 65);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(w, h);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.12;
    this.container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.06;
    this.controls.maxPolarAngle = Math.PI * 0.485;
    this.controls.minDistance = 6;
    this.controls.maxDistance = 650;
    this.controls.autoRotate = true;
    this.controls.autoRotateSpeed = 0.65;

    // Stop auto-rotate as soon as user grabs the scene to inspect manually
    this.renderer.domElement.addEventListener('pointerdown', () => {
      this.controls.autoRotate = false;
      const btn = document.getElementById('btn3dAutoRotate');
      if (btn) btn.classList.remove('active');
    });

    this.siteGroup = new THREE.Group();
    this.scene.add(this.siteGroup);

    this.panelTexture = createSolarCellTexture();
    this.sceneRadius = 40;
    this.latitudeDeg = 37.8746;
    this.seasonDeclination = 23.44; // +23.44 Summer, 0 Equinox, -23.44 Winter
    this.sunArcLine = null;
    this.sunHour = 13.0;
    this.lastElevationDeg = 72.0;
    this.dropAnimStart = 0;
    this.panelInstancedMesh = null;
    this.panelTargets = [];
    this.terrainExag = 1.0;
    this.lastAnalysisData = null;

    this._setupLightingAndEnvironment();
    this.setSunHour(this.sunHour);

    window.addEventListener('resize', () => this.resize());
    this._animate = this._animate.bind(this);
    requestAnimationFrame(this._animate);
  }

  _setupLightingAndEnvironment() {
    this.hemiLight = new THREE.HemisphereLight('#93C5FD', '#1E293B', 0.85);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight('#FFFBEB', 2.4);
    this.sunLight.castShadow = true;
    this.sunLight.shadow.mapSize.width = 2048;
    this.sunLight.shadow.mapSize.height = 2048;
    this.sunLight.shadow.bias = -0.0005;
    this.scene.add(this.sunLight);

    // Visible glowing Sun Orb
    const sunGeo = new THREE.SphereGeometry(2.6, 24, 24);
    const sunMat = new THREE.MeshBasicMaterial({ color: '#FBBF24' });
    this.sunOrb = new THREE.Mesh(sunGeo, sunMat);
    this.scene.add(this.sunOrb);

    // Subtle ground horizon grid
    this.groundPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(1600, 1600),
      new THREE.MeshStandardMaterial({ color: '#080E1C', roughness: 0.95, metalness: 0.05 })
    );
    this.groundPlane.rotation.x = -Math.PI / 2;
    this.groundPlane.position.y = -0.05;
    this.groundPlane.receiveShadow = true;
    this.scene.add(this.groundPlane);

    this.gridHelper = new THREE.GridHelper(500, 50, '#1E3A8A', '#0F172A');
    this.gridHelper.position.y = 0.01;
    this.scene.add(this.gridHelper);
  }

  _solarVector(hourFloat, latDeg, declDeg, dist) {
    const lat = THREE.MathUtils.degToRad(latDeg);
    const decl = THREE.MathUtils.degToRad(declDeg);
    const hRad = THREE.MathUtils.degToRad((hourFloat - 12.0) * 15.0);

    const sinEl = Math.sin(lat) * Math.sin(decl) + Math.cos(lat) * Math.cos(decl) * Math.cos(hRad);
    const clampedSin = Math.max(0.04, Math.min(1.0, sinEl));
    const elRad = Math.asin(clampedSin);
    const cosEl = Math.max(1e-4, Math.cos(elRad));

    // In local 3D coords: +X = East, +Y = Up, +Z = South
    const eastComponent = -Math.cos(decl) * Math.sin(hRad) / cosEl;
    const southComponent = (Math.sin(lat) * clampedSin - Math.sin(decl)) / (Math.cos(lat) * cosEl);

    const sunX = eastComponent * cosEl * dist;
    const sunY = Math.sin(elRad) * dist;
    const sunZ = southComponent * cosEl * dist;
    return {
      vec: new THREE.Vector3(sunX, sunY, sunZ),
      elevationDeg: THREE.MathUtils.radToDeg(elRad),
    };
  }

  _rebuildSunArc() {
    if (this.sunArcLine) {
      this.siteGroup.remove(this.sunArcLine);
      this.sunArcLine.geometry.dispose();
      this.sunArcLine = null;
    }
    const arcDist = Math.max(65, this.sceneRadius * 1.85) * 0.85;
    const arcPts = [];
    for (let h = 6.0; h <= 19.0; h += 0.25) {
      arcPts.push(this._solarVector(h, this.latitudeDeg, this.seasonDeclination, arcDist).vec);
    }
    this.sunArcLine = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(arcPts),
      new THREE.LineDashedMaterial({
        color: '#F59E0B',
        dashSize: 2.2,
        gapSize: 1.3,
        opacity: 0.55,
        transparent: true,
      })
    );
    this.sunArcLine.computeLineDistances();
    this.siteGroup.add(this.sunArcLine);
  }

  setSeason(seasonKey) {
    if (seasonKey === 'winter') this.seasonDeclination = -23.44;
    else if (seasonKey === 'equinox') this.seasonDeclination = 0.0;
    else this.seasonDeclination = 23.44;
    this._rebuildSunArc();
    return this.setSunHour(this.sunHour);
  }

  setSunHour(hour) {
    this.sunHour = Math.max(6, Math.min(19, hour));
    const dist = Math.max(65, this.sceneRadius * 1.85);
    const { vec, elevationDeg } = this._solarVector(
      this.sunHour,
      this.latitudeDeg,
      this.seasonDeclination,
      dist
    );
    this.lastElevationDeg = elevationDeg;

    this.sunLight.position.copy(vec);
    this.sunOrb.position.copy(vec.clone().multiplyScalar(0.85));

    const elevationRatio = Math.max(0, Math.min(1, elevationDeg / 75.0));
    const sunColor = new THREE.Color().lerpColors(
      new THREE.Color('#F97316'),
      new THREE.Color('#FFFBEB'),
      Math.pow(elevationRatio, 0.55)
    );
    this.sunLight.color.copy(sunColor);
    this.sunOrb.material.color.copy(sunColor);
    this.sunLight.intensity = 0.65 + elevationRatio * 2.15;
    return elevationDeg;
  }

  toggleTerrainExaggeration() {
    this.terrainExag = this.terrainExag > 1.5 ? 1.0 : 2.5;
    if (this.lastAnalysisData) this.updateSite(this.lastAnalysisData);
    return this.terrainExag > 1.5;
  }

  _pointInPolygon(x, y, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1];
      const xj = poly[j][0], yj = poly[j][1];
      const intersect = ((yi > y) !== (yj > y)) && (x < ((xj - xi) * (y - yi)) / ((yj - yi) || 1e-9) + xi);
      if (intersect) inside = !inside;
    }
    return inside;
  }

  _sampleTerrain(terrain, wx, wy) {
    if (!terrain || !terrain.elevations_rel_m || !terrain.elevations_rel_m.length) return 0;
    const nx = terrain.grid_nx || terrain.elevations_rel_m[0].length;
    const ny = terrain.grid_ny || terrain.elevations_rel_m.length;
    if (nx < 2 || ny < 2) return 0;
    const gx0 = terrain.grid_x_min, gx1 = terrain.grid_x_max;
    const gy0 = terrain.grid_y_min, gy1 = terrain.grid_y_max;
    const u = Math.max(0, Math.min(1, (wx - gx0) / Math.max(1e-3, gx1 - gx0))) * (nx - 1);
    const v = Math.max(0, Math.min(1, (wy - gy0) / Math.max(1e-3, gy1 - gy0))) * (ny - 1);
    const i0 = Math.min(nx - 2, Math.floor(u));
    const j0 = Math.min(ny - 2, Math.floor(v));
    const fu = u - i0;
    const fv = v - j0;
    const z00 = terrain.elevations_rel_m[j0][i0];
    const z10 = terrain.elevations_rel_m[j0][i0 + 1];
    const z01 = terrain.elevations_rel_m[j0 + 1][i0];
    const z11 = terrain.elevations_rel_m[j0 + 1][i0 + 1];
    const z0 = z00 + (z10 - z00) * fu;
    const z1 = z01 + (z11 - z01) * fu;
    return (z0 + (z1 - z0) * fv) * this.terrainExag;
  }

  _subdivideRing(pts, stepM = 8) {
    const out = [];
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i];
      const b = pts[(i + 1) % pts.length];
      const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
      const n = Math.max(1, Math.ceil(d / stepM));
      for (let k = 0; k < n; k++) {
        const t = k / n;
        out.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]);
      }
    }
    return out;
  }

  updateSite(analysisData) {
    if (!this.container || !analysisData) return;
    this.lastAnalysisData = analysisData;

    // Clear previous site meshes
    while (this.siteGroup.children.length > 0) {
      const child = this.siteGroup.children.pop();
      if (child.geometry) child.geometry.dispose();
    }
    this.panelInstancedMesh = null;
    this.panelTargets = [];

    const geom = analysisData.geometry_result;
    const outerPolys = (analysisData.outer_polygons_m && analysisData.outer_polygons_m.length)
      ? analysisData.outer_polygons_m
      : (geom.outer_polygons && geom.outer_polygons.length)
        ? geom.outer_polygons
        : (analysisData.roof_coords_m && analysisData.roof_coords_m.length ? [analysisData.roof_coords_m] : []);

    if (analysisData.solar_data && typeof analysisData.solar_data.latitude === 'number') {
      this.latitudeDeg = analysisData.solar_data.latitude;
    }
    if (!outerPolys.length || outerPolys[0].length < 3) return;

    // Center coordinates around (0, 0) across ALL outer parcels (X = East, Z = -North)
    const allPts = outerPolys.flat();
    const xs = allPts.map((p) => p[0]);
    const ys = allPts.map((p) => p[1]);
    const cx = (Math.min(...xs) + Math.max(...xs)) / 2;
    const cy = (Math.min(...ys) + Math.max(...ys)) / 2;
    const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), 20);
    this.sceneRadius = span * 0.75;

    // Update shadow camera frustum to match site scale
    const camBound = span * 0.95;
    this.sunLight.shadow.camera.left = -camBound;
    this.sunLight.shadow.camera.right = camBound;
    this.sunLight.shadow.camera.top = camBound;
    this.sunLight.shadow.camera.bottom = -camBound;
    this.sunLight.shadow.camera.near = 1;
    this.sunLight.shadow.camera.far = span * 4.5;
    this.sunLight.shadow.camera.updateProjectionMatrix();

    const isLand = geom.installation_type === 'land_parcel';
    const terrain = isLand ? (analysisData.terrain_data || null) : null;
    const hasTerrain = Boolean(terrain && terrain.elevations_rel_m && terrain.elevations_rel_m.length >= 2);
    const roofType = !isLand ? (geom.roof_type || 'flat') : 'flat';
    const roofPitchRad = THREE.MathUtils.degToRad(geom.roof_pitch_deg || 0);
    const alignYaw = THREE.MathUtils.degToRad(geom.alignment_angle_deg || 0);
    const baseHeight = isLand ? 0.35 : (roofType === 'flat' ? 9.2 : 7.6);

    // Helper: terrain height at local meter (wx, wy)
    const groundY = (wx, wy) => (hasTerrain ? this._sampleTerrain(terrain, wx, wy) : 0);

    // Compute pitched roof surface height function in ridge-aligned (u, v) frame for gable/shed roofs
    let roofMinV = 0, roofMaxV = 1, roofMidV = 0.5, roofRidgeRise = 0;
    const cosA = Math.cos(-alignYaw), sinA = Math.sin(-alignYaw);
    const toLocalUV = (wx, wy) => {
      const dx = wx - cx, dy = wy - cy;
      return [dx * cosA - dy * sinA, dx * sinA + dy * cosA];
    };
    if (!isLand && roofType !== 'flat') {
      const vs = outerPolys[0].map((p) => toLocalUV(p[0], p[1])[1]);
      roofMinV = Math.min(...vs);
      roofMaxV = Math.max(...vs);
      roofMidV = (roofMinV + roofMaxV) / 2;
      roofRidgeRise = (roofType === 'gable' ? (roofMaxV - roofMinV) / 2 : (roofMaxV - roofMinV)) * Math.tan(roofPitchRad);
    }
    const roofSurfaceY = (wx, wy) => {
      if (isLand) return baseHeight + groundY(wx, wy);
      if (roofType === 'flat') return baseHeight;
      const [, v] = toLocalUV(wx, wy);
      if (roofType === 'gable') {
        const halfV = Math.max(0.5, (roofMaxV - roofMinV) / 2);
        const h = Math.max(0, (halfV - Math.abs(v - roofMidV)) * Math.tan(roofPitchRad));
        return baseHeight + h;
      }
      // shed (single slope rising from minV to maxV)
      return baseHeight + Math.max(0, (v - roofMinV) * Math.tan(roofPitchRad));
    };

    const wallMat = new THREE.MeshStandardMaterial({
      color: isLand ? '#14532D' : '#1E293B',
      roughness: isLand ? 0.9 : 0.72,
      metalness: isLand ? 0.04 : 0.18,
    });
    const topDeckMat = new THREE.MeshStandardMaterial({
      color: isLand ? '#166534' : (roofType === 'flat' ? '#334155' : '#475569'),
      roughness: 0.8,
      metalness: 0.12,
      side: THREE.DoubleSide,
    });

    // 1A. Real 3D DEM Sculpted Terrain Mesh (for Arazi GES)
    if (isLand && hasTerrain) {
      const segs = 56;
      const gW = Math.max(10, terrain.grid_x_max - terrain.grid_x_min);
      const gH = Math.max(10, terrain.grid_y_max - terrain.grid_y_min);
      const gCx = (terrain.grid_x_min + terrain.grid_x_max) / 2 - cx;
      const gCy = (terrain.grid_y_min + terrain.grid_y_max) / 2 - cy;

      const tGeo = new THREE.PlaneGeometry(gW, gH, segs, segs);
      tGeo.rotateX(-Math.PI / 2);
      const posAttr = tGeo.attributes.position;
      const colors = new Float32Array(posAttr.count * 3);
      const maxRel = Math.max(0.5, (terrain.elevation_diff_m || 1) * this.terrainExag);

      const cValleyIn = new THREE.Color('#14532D');
      const cPeakIn = new THREE.Color('#2E7D32');
      const cOutLow = new THREE.Color('#0B1324');
      const cOutHigh = new THREE.Color('#1E293B');
      const tmpC = new THREE.Color();

      for (let i = 0; i < posAttr.count; i++) {
        const vx = posAttr.getX(i) + gCx;
        const vz = posAttr.getZ(i) - gCy;
        const wx = vx + cx;
        const wy = -vz + cy;
        const elev = this._sampleTerrain(terrain, wx, wy);
        const inside = outerPolys.some((ring) => this._pointInPolygon(wx, wy, ring));
        posAttr.setX(i, vx);
        posAttr.setZ(i, vz);
        posAttr.setY(i, elev + (inside ? baseHeight : 0.05));

        const tNorm = Math.max(0, Math.min(1, elev / maxRel));
        if (inside) tmpC.lerpColors(cValleyIn, cPeakIn, tNorm);
        else tmpC.lerpColors(cOutLow, cOutHigh, tNorm);
        colors[i * 3] = tmpC.r;
        colors[i * 3 + 1] = tmpC.g;
        colors[i * 3 + 2] = tmpC.b;
      }
      tGeo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
      tGeo.computeVertexNormals();

      const tMesh = new THREE.Mesh(
        tGeo,
        new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.92, metalness: 0.04 })
      );
      tMesh.receiveShadow = true;
      this.siteGroup.add(tMesh);

      // Draw terrain-hugging perimeter fences
      outerPolys.forEach((roofPts) => {
        if (roofPts.length < 3) return;
        const sub = this._subdivideRing(roofPts, 7);
        const borderPoints3D = sub.map((pt) => new THREE.Vector3(pt[0] - cx, baseHeight + groundY(pt[0], pt[1]) + 0.35, -(pt[1] - cy)));
        borderPoints3D.push(borderPoints3D[0].clone());
        const borderLine = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints(borderPoints3D),
          new THREE.LineBasicMaterial({ color: '#34D399' })
        );
        this.siteGroup.add(borderLine);
      });
    } else {
      // 1B. Building Extrusion (Flat / Gable / Shed Rooftop) or Flat Land Fallback
      outerPolys.forEach((roofPts) => {
        if (roofPts.length < 3) return;
        const outerShape = new THREE.Shape();
        roofPts.forEach((pt, idx) => {
          const lx = pt[0] - cx;
          const ly = pt[1] - cy;
          if (idx === 0) outerShape.moveTo(lx, ly);
          else outerShape.lineTo(lx, ly);
        });
        outerShape.closePath();

        const extrudeGeo = new THREE.ExtrudeGeometry(outerShape, {
          depth: baseHeight,
          bevelEnabled: roofType === 'flat',
          bevelThickness: 0.12,
          bevelSize: 0.12,
          bevelSegments: 2,
        });
        extrudeGeo.rotateX(-Math.PI / 2);

        const baseMesh = new THREE.Mesh(extrudeGeo, [topDeckMat, wallMat]);
        baseMesh.castShadow = true;
        baseMesh.receiveShadow = true;
        this.siteGroup.add(baseMesh);

        // True 3D Pitched Roof Cap (Gable / Shed) built over the extruded walls
        if (!isLand && roofType !== 'flat') {
          const uvs = roofPts.map((p) => toLocalUV(p[0], p[1]));
          const minU = Math.min(...uvs.map((q) => q[0]));
          const maxU = Math.max(...uvs.map((q) => q[0]));
          const cosB = Math.cos(alignYaw), sinB = Math.sin(alignYaw);
          const uvToWorld = (u, v) => [u * cosB - v * sinB + cx, u * sinB + v * cosB + cy];

          const roofVerts = [];
          const pushTri = (a, b, c) => {
            roofVerts.push(a[0] - cx, a[2], -(a[1] - cy));
            roofVerts.push(b[0] - cx, b[2], -(b[1] - cy));
            roofVerts.push(c[0] - cx, c[2], -(c[1] - cy));
          };

          const pSW = uvToWorld(minU, roofMinV);
          const pSE = uvToWorld(maxU, roofMinV);
          const pNE = uvToWorld(maxU, roofMaxV);
          const pNW = uvToWorld(minU, roofMaxV);

          if (roofType === 'gable') {
            const rW = uvToWorld(minU, roofMidV);
            const rE = uvToWorld(maxU, roofMidV);
            const ridgeY = baseHeight + roofRidgeRise;

            // Front (South) roof slope
            const sw = [pSW[0], pSW[1], baseHeight];
            const se = [pSE[0], pSE[1], baseHeight];
            const re = [rE[0], rE[1], ridgeY];
            const rw = [rW[0], rW[1], ridgeY];
            pushTri(sw, se, re);
            pushTri(sw, re, rw);

            // Back (North) roof slope
            const ne = [pNE[0], pNE[1], baseHeight];
            const nw = [pNW[0], pNW[1], baseHeight];
            pushTri(rw, re, ne);
            pushTri(rw, ne, nw);

            // Triangular gable end walls (West & East)
            const gableVerts = [];
            const pushGable = (a, b, c) => {
              gableVerts.push(a[0] - cx, a[2], -(a[1] - cy));
              gableVerts.push(b[0] - cx, b[2], -(b[1] - cy));
              gableVerts.push(c[0] - cx, c[2], -(c[1] - cy));
            };
            pushGable(sw, nw, rw);
            pushGable(se, re, ne);

            const gGeo = new THREE.BufferGeometry();
            gGeo.setAttribute('position', new THREE.Float32BufferAttribute(gableVerts, 3));
            gGeo.computeVertexNormals();
            const gMesh = new THREE.Mesh(gGeo, new THREE.MeshStandardMaterial({ color: '#1E293B', roughness: 0.78, side: THREE.DoubleSide }));
            gMesh.castShadow = true;
            gMesh.receiveShadow = true;
            this.siteGroup.add(gMesh);

            // Golden ridge beam along the peak
            const ridgeBeam = new THREE.Line(
              new THREE.BufferGeometry().setFromPoints([
                new THREE.Vector3(rW[0] - cx, ridgeY + 0.08, -(rW[1] - cy)),
                new THREE.Vector3(rE[0] - cx, ridgeY + 0.08, -(rE[1] - cy)),
              ]),
              new THREE.LineBasicMaterial({ color: '#FBBF24' })
            );
            this.siteGroup.add(ridgeBeam);
          } else {
            // Single-slope Shed roof
            const highY = baseHeight + roofRidgeRise;
            const sw = [pSW[0], pSW[1], baseHeight];
            const se = [pSE[0], pSE[1], baseHeight];
            const ne = [pNE[0], pNE[1], highY];
            const nw = [pNW[0], pNW[1], highY];
            pushTri(sw, se, ne);
            pushTri(sw, ne, nw);

            // Side & back vertical enclosure walls for shed
            const shedWalls = [];
            const pushW = (a, b, c) => {
              shedWalls.push(a[0] - cx, a[2], -(a[1] - cy));
              shedWalls.push(b[0] - cx, b[2], -(b[1] - cy));
              shedWalls.push(c[0] - cx, c[2], -(c[1] - cy));
            };
            const neB = [pNE[0], pNE[1], baseHeight];
            const nwB = [pNW[0], pNW[1], baseHeight];
            pushW(nwB, neB, ne);
            pushW(nwB, ne, nw);
            pushW(sw, nwB, nw);
            pushW(se, ne, neB);

            const wGeo = new THREE.BufferGeometry();
            wGeo.setAttribute('position', new THREE.Float32BufferAttribute(shedWalls, 3));
            wGeo.computeVertexNormals();
            this.siteGroup.add(new THREE.Mesh(wGeo, new THREE.MeshStandardMaterial({ color: '#1E293B', roughness: 0.78, side: THREE.DoubleSide })));
          }

          const rGeo = new THREE.BufferGeometry();
          rGeo.setAttribute('position', new THREE.Float32BufferAttribute(roofVerts, 3));
          rGeo.computeVertexNormals();
          const rMesh = new THREE.Mesh(
            rGeo,
            new THREE.MeshStandardMaterial({ color: '#7C2D12', roughness: 0.72, metalness: 0.14, side: THREE.DoubleSide })
          );
          rMesh.castShadow = true;
          rMesh.receiveShadow = true;
          this.siteGroup.add(rMesh);
        }

        // 2. Perimeter Fence (Land) or Parapet Outline (Roof)
        const borderPoints3D = roofPts.map((pt) => new THREE.Vector3(pt[0] - cx, roofSurfaceY(pt[0], pt[1]) + 0.2, -(pt[1] - cy)));
        borderPoints3D.push(borderPoints3D[0].clone());
        const borderLine = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints(borderPoints3D),
          new THREE.LineBasicMaterial({ color: isLand ? '#34D399' : '#FBBF24' })
        );
        this.siteGroup.add(borderLine);
      });
    }

    // Usable Setback Dashed Outlines (all merged/separate usable zones)
    const usableList = (geom.usable_polygons && geom.usable_polygons.length)
      ? geom.usable_polygons
      : (geom.usable_polygon_coords && geom.usable_polygon_coords.length ? [geom.usable_polygon_coords] : []);
    usableList.forEach((uRing) => {
      if (uRing.length < 3) return;
      const subU = hasTerrain ? this._subdivideRing(uRing, 8) : uRing;
      const uPts = subU.map(
        (pt) => new THREE.Vector3(pt[0] - cx, roofSurfaceY(pt[0], pt[1]) + 0.16, -(pt[1] - cy))
      );
      uPts.push(uPts[0].clone());
      const uGeo = new THREE.BufferGeometry().setFromPoints(uPts);
      const uLine = new THREE.Line(
        uGeo,
        new THREE.LineDashedMaterial({ color: '#34D399', dashSize: 1.2, gapSize: 0.7 })
      );
      uLine.computeLineDistances();
      this.siteGroup.add(uLine);
    });

    // 3. 3D Obstacles (Chimneys / HVAC units)
    for (const obs of geom.obstacle_polygons || []) {
      if (obs.length < 3) continue;
      const obsShape = new THREE.Shape();
      obs.forEach((pt, idx) => {
        if (idx === 0) obsShape.moveTo(pt[0] - cx, pt[1] - cy);
        else obsShape.lineTo(pt[0] - cx, pt[1] - cy);
      });
      obsShape.closePath();
      const obsGeo = new THREE.ExtrudeGeometry(obsShape, { depth: 2.1, bevelEnabled: false });
      obsGeo.rotateX(-Math.PI / 2);
      const obsMesh = new THREE.Mesh(
        obsGeo,
        new THREE.MeshStandardMaterial({ color: '#DC2626', roughness: 0.55 })
      );
      const obsCx = obs.reduce((s, p) => s + p[0], 0) / obs.length;
      const obsCy = obs.reduce((s, p) => s + p[1], 0) / obs.length;
      obsMesh.position.y = roofSurfaceY(obsCx, obsCy);
      obsMesh.castShadow = true;
      obsMesh.receiveShadow = true;
      this.siteGroup.add(obsMesh);
    }

    // 4. Instanced 3D Photovoltaic Panels + Mounting Racks
    const panels = geom.panel_polygons || [];
    const panelSides = geom.panel_sides || [];
    const tiltRad = (!isLand && roofType !== 'flat')
      ? roofPitchRad
      : THREE.MathUtils.degToRad(analysisData.tilt_deg || (isLand ? 30 : 15));

    if (panels.length > 0) {
      // Measure first panel footprint dimensions
      const p0 = panels[0];
      const wSide = Math.hypot(p0[1][0] - p0[0][0], p0[1][1] - p0[0][1]);
      const hSide = Math.hypot(p0[2][0] - p0[1][0], p0[2][1] - p0[1][1]);
      const needsCosUnproject = isLand || roofType !== 'flat';
      const realDepth = needsCosUnproject ? hSide / Math.max(0.4, Math.cos(tiltRad)) : hSide;

      const panelGeo = new THREE.BoxGeometry(wSide * 0.97, 0.055, realDepth * 0.97);
      const frameMat = new THREE.MeshStandardMaterial({ color: '#E2E8F0', metalness: 0.75, roughness: 0.28 });
      const cellMat = new THREE.MeshStandardMaterial({
        map: this.panelTexture,
        metalness: 0.55,
        roughness: 0.18,
      });

      const mats = [frameMat, frameMat, cellMat, frameMat, frameMat, frameMat];
      const instMesh = new THREE.InstancedMesh(panelGeo, mats, panels.length);
      instMesh.castShadow = true;
      instMesh.receiveShadow = true;

      const rackLift = isLand ? 1.15 : (roofType !== 'flat' ? 0.16 : 0.42);

      for (let i = 0; i < panels.length; i++) {
        const poly = panels[i];
        const wx = (poly[0][0] + poly[2][0]) / 2;
        const wy = (poly[0][1] + poly[2][1]) / 2;
        const px = wx - cx;
        const py = wy - cy;
        const surfY = roofSurfaceY(wx, wy);

        const side = panelSides[i] || 0;
        const panelTilt = (!isLand && roofType === 'gable' && side < 0) ? -tiltRad : tiltRad;

        const targetPos = new THREE.Vector3(px, surfY + rackLift, -py);
        const euler = new THREE.Euler(panelTilt, alignYaw, 0, 'YXZ');
        const quat = new THREE.Quaternion().setFromEuler(euler);

        this.panelTargets.push({ pos: targetPos, quat });
      }

      this.panelInstancedMesh = instMesh;
      this.dropAnimStart = performance.now();
      this.dropAnimDone = false;
      this.siteGroup.add(instMesh);
    }

    // 4b. 3D Beton Trafo Köşkü (Step-Up Substation Kiosk sitting on terrain elevation)
    const trBoxes = geom.transformer_boxes || [];
    if (trBoxes.length > 0) {
      const concreteMat = new THREE.MeshStandardMaterial({ color: '#E2E8F0', roughness: 0.78, metalness: 0.08 });
      const roofCapMat = new THREE.MeshStandardMaterial({ color: '#64748B', roughness: 0.65, metalness: 0.25 });
      const doorMat = new THREE.MeshStandardMaterial({ color: '#1E293B', roughness: 0.5, metalness: 0.55 });
      const hvBandMat = new THREE.MeshStandardMaterial({ color: '#F97316', emissive: '#EA580C', emissiveIntensity: 0.25, roughness: 0.35 });
      const insulatorMat = new THREE.MeshStandardMaterial({ color: '#991B1B', roughness: 0.25, metalness: 0.35 });

      trBoxes.forEach((boxPts) => {
        if (boxPts.length < 4) return;
        const twx = (boxPts[0][0] + boxPts[2][0]) / 2;
        const twy = (boxPts[0][1] + boxPts[2][1]) / 2;
        const bx = twx - cx;
        const by = twy - cy;
        const bw = Math.max(3.6, Math.abs(boxPts[1][0] - boxPts[0][0]));
        const bd = Math.max(2.4, Math.abs(boxPts[2][1] - boxPts[1][1]));
        const bh = 3.1;

        const kioskGroup = new THREE.Group();
        kioskGroup.position.set(bx, isLand ? baseHeight + groundY(twx, twy) : 0, -by);

        const body = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), concreteMat);
        body.position.y = bh / 2;
        body.castShadow = true;
        body.receiveShadow = true;
        kioskGroup.add(body);

        const roofCap = new THREE.Mesh(new THREE.BoxGeometry(bw + 0.35, 0.24, bd + 0.35), roofCapMat);
        roofCap.position.y = bh + 0.12;
        roofCap.castShadow = true;
        kioskGroup.add(roofCap);

        const hvBand = new THREE.Mesh(new THREE.BoxGeometry(bw + 0.08, 0.28, bd + 0.08), hvBandMat);
        hvBand.position.y = bh - 0.32;
        kioskGroup.add(hvBand);

        [-bw * 0.22, bw * 0.22].forEach((dx) => {
          const door = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.26, 2.0, 0.08), doorMat);
          door.position.set(dx, 1.05, bd / 2 + 0.03);
          kioskGroup.add(door);
        });

        [-0.75, 0, 0.75].forEach((ix) => {
          const bush = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.15, 0.85, 10), insulatorMat);
          bush.position.set(ix, bh + 0.65, 0);
          kioskGroup.add(bush);
        });

        this.siteGroup.add(kioskGroup);
      });
    }

    // 4c. 3D String Inverter Stations (sitting on terrain/roof)
    const invPos = geom.inverter_positions || [];
    if (invPos.length > 0) {
      const invMat = new THREE.MeshStandardMaterial({ color: '#FACC15', emissive: '#CA8A04', emissiveIntensity: 0.18, roughness: 0.32, metalness: 0.4 });
      const legMat = new THREE.MeshStandardMaterial({ color: '#94A3B8', roughness: 0.5, metalness: 0.7 });
      const invGeo = new THREE.BoxGeometry(1.15, 0.95, 0.52);
      const legGeo = new THREE.BoxGeometry(0.14, 1.05, 0.14);

      invPos.forEach(([ix, iy]) => {
        const g = new THREE.Group();
        g.position.set(ix - cx, roofSurfaceY(ix, iy), -(iy - cy));
        const boxM = new THREE.Mesh(invGeo, invMat);
        boxM.position.y = 1.25;
        boxM.castShadow = true;
        g.add(boxM);
        [-0.4, 0.4].forEach((lx) => {
          const leg = new THREE.Mesh(legGeo, legMat);
          leg.position.set(lx, 0.52, 0);
          g.add(leg);
        });
        this.siteGroup.add(g);
      });
    }

    // 4d. 3D AC Collector Cable Routes (terrain-hugging cyan line)
    const routes = geom.cable_routes || [];
    if (routes.length > 0) {
      const cableMat = new THREE.LineBasicMaterial({ color: '#22D3EE', opacity: 0.85, transparent: true });
      routes.forEach((rPts) => {
        if (rPts.length < 2) return;
        const pts3 = [];
        for (let k = 0; k < rPts.length - 1; k++) {
          const a = rPts[k], b = rPts[k + 1];
          const steps = hasTerrain ? Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 8)) : 1;
          for (let s = 0; s < steps; s++) {
            const t = s / steps;
            const wx = a[0] + (b[0] - a[0]) * t;
            const wy = a[1] + (b[1] - a[1]) * t;
            pts3.push(new THREE.Vector3(wx - cx, roofSurfaceY(wx, wy) + 0.24, -(wy - cy)));
          }
        }
        const last = rPts[rPts.length - 1];
        pts3.push(new THREE.Vector3(last[0] - cx, roofSurfaceY(last[0], last[1]) + 0.24, -(last[1] - cy)));
        const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts3), cableMat);
        this.siteGroup.add(line);
      });
    }

    // 5. Latitude-exact Solar Arc Guide Ring above facility
    this.sunArcLine = null;
    this._rebuildSunArc();

    this.setSunHour(this.sunHour);
    this.setCameraPreset('perspective');
  }

  setCameraPreset(mode) {
    if (!this.camera || !this.controls) return;
    const r = Math.max(28, this.sceneRadius);
    this.controls.target.set(0, 4, 0);

    if (mode === 'top') {
      this.camera.position.set(0, r * 1.85, 0.01);
    } else if (mode === 'close') {
      this.camera.position.set(r * 0.36, 13.5, r * 0.42);
    } else {
      this.camera.position.set(r * 1.15, r * 0.88, r * 1.25);
    }
    this.controls.update();
  }

  toggleAutoRotate() {
    if (!this.controls) return false;
    this.controls.autoRotate = !this.controls.autoRotate;
    return this.controls.autoRotate;
  }

  resize() {
    if (!this.container || !this.renderer) return;
    const w = this.container.clientWidth;
    const h = this.container.clientHeight;
    if (w < 10 || h < 10) return;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
  }

  _animate(now) {
    requestAnimationFrame(this._animate);

    // Smooth staggered panel drop-in animation on new model load
    if (this.panelInstancedMesh && this.panelTargets.length > 0 && !this.dropAnimDone) {
      const elapsed = now - this.dropAnimStart;
      const total = this.panelTargets.length;
      const instant = total > 8000 || elapsed >= 1100;
      const dummy = new THREE.Object3D();
      for (let i = 0; i < total; i++) {
        const t = this.panelTargets[i];
        if (instant) {
          dummy.position.copy(t.pos);
          dummy.quaternion.copy(t.quat);
          dummy.scale.setScalar(1.0);
        } else {
          const delay = (i / total) * 380;
          const localP = Math.max(0, Math.min(1, (elapsed - delay) / 420));
          const eased = 1 - Math.pow(1 - localP, 3);
          dummy.position.set(t.pos.x, t.pos.y + (1 - eased) * 14, t.pos.z);
          dummy.quaternion.copy(t.quat);
          dummy.scale.setScalar(0.2 + 0.8 * eased);
        }
        dummy.updateMatrix();
        this.panelInstancedMesh.setMatrixAt(i, dummy.matrix);
      }
      this.panelInstancedMesh.instanceMatrix.needsUpdate = true;
      if (instant) this.dropAnimDone = true;
    }

    if (this.controls) this.controls.update();
    if (this.renderer && this.scene && this.camera) {
      this.renderer.render(this.scene, this.camera);
    }
  }
}

window.addEventListener('DOMContentLoaded', () => {
  try {
    window.solarTwin3D = new SolarDigitalTwin3D('threeContainer');
    if (window.__pending3DSiteData) {
      window.solarTwin3D.updateSite(window.__pending3DSiteData);
    }
  } catch (err) {
    console.warn('3D WebGL Digital Twin fallback:', err);
  }
});
