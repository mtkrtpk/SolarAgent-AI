/* SolarAgent AI — Interactive 3D Exploded-View 550W Solar Panel Anatomy (Three.js) */

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const PANEL_LAYERS_META = [
  {
    id: 'frame',
    name: '1. Anodize Alüminyum Çerçeve',
    thickness: '35 mm • 6005-T6 Alaşım',
    role: '5400 Pa kar yükü ve 2400 Pa rüzgar basıncına karşı yapısal rijitlik ve korozyon direnci sağlar.',
    yOffset: 1.55,
  },
  {
    id: 'glass',
    name: '2. Temperli AR Kaplamalı Solar Cam',
    thickness: '3.2 mm • %94.2 Işık Geçirgenliği',
    role: 'Düşük demirli temperli cam dolu ve darbelere karşı korur; anti-reflektif (AR) kaplama ışık kaybını azaltır.',
    yOffset: 1.05,
  },
  {
    id: 'eva_top',
    name: '3. Üst EVA Enkapsülasyon Filmi',
    thickness: '0.45 mm • UV Dayanımlı Polimer',
    role: 'Cam ile silikon hücreleri vakum altında lamine ederek nem, toz ve termal genleşme stresini emer.',
    yOffset: 0.55,
  },
  {
    id: 'cells',
    name: '4. 144 Half-Cut Monokristal Hücreler',
    thickness: '0.18 mm • %21.8 Verimlilik (N-Type)',
    role: 'Güneş fotonlarını doğru akım (DC) elektriğe dönüştüren 10-Busbar (MBB) yarım kesim silikon hücre matrisi.',
    yOffset: 0.0,
  },
  {
    id: 'eva_bot',
    name: '5. Alt EVA Enkapsülasyon Filmi',
    thickness: '0.45 mm • Optik Yansıtıcı',
    role: 'Hücrelerin alt yüzeyini izole eder ve arka katmanla sızdırmaz bağ kurar.',
    yOffset: -0.52,
  },
  {
    id: 'backsheet',
    name: '6. Arka Koruyucu Katman (Backsheet)',
    thickness: '0.32 mm • Tedlar / PVDF',
    role: '1500V DC elektriksel yalıtım, nem bariyeri ve 25+ yıl dış ortam dayanımı sağlar.',
    yOffset: -1.02,
  },
  {
    id: 'jbox',
    name: '7. IP68 Bağlantı Kutusu & Montaj Rayı',
    thickness: 'IP68 • 3 Bypass Diyot + MC4',
    role: 'Gölgelenmede sıcak nokta (hotspot) oluşumunu engelleyen bypass diyotları ve alüminyum taşıyıcı konstrüksiyon.',
    yOffset: -1.58,
  },
];

function createDetailedHalfCutTexture() {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 1024;
  const ctx = c.getContext('2d');

  // Deep white backsheet micro-gaps
  ctx.fillStyle = '#E2E8F0';
  ctx.fillRect(0, 0, 512, 1024);

  const cols = 6;
  const rows = 24; // 144 half-cut cells!
  const padX = 14;
  const padY = 14;
  const gap = 3;
  const centerGap = 14;
  const cw = (512 - padX * 2 - gap * (cols - 1)) / cols;
  const ch = (1024 - padY * 2 - gap * (rows - 2) - centerGap) / rows;

  for (let r = 0; r < rows; r++) {
    const extraY = r >= rows / 2 ? centerGap : 0;
    const y = padY + r * (ch + gap) + extraY;
    for (let col = 0; col < cols; col++) {
      const x = padX + col * (cw + gap);
      const grad = ctx.createLinearGradient(x, y, x + cw, y + ch);
      grad.addColorStop(0, '#091B42');
      grad.addColorStop(0.5, '#123175');
      grad.addColorStop(1, '#08173A');
      ctx.fillStyle = grad;
      ctx.fillRect(x, y, cw, ch);

      // Fine silver Multi-Busbars (MBB)
      ctx.fillStyle = 'rgba(203, 213, 225, 0.55)';
      for (let b = 1; b <= 4; b++) {
        ctx.fillRect(x + (cw * b) / 5, y, 0.9, ch);
      }
    }
  }

  // Center horizontal collector busbar
  ctx.fillStyle = '#CBD5E1';
  ctx.fillRect(padX, 512 - 3, 512 - padX * 2, 6);

  const tex = new THREE.CanvasTexture(c);
  tex.anisotropy = 8;
  return tex;
}

function createGlassSheenTexture() {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 512;
  const ctx = c.getContext('2d');
  const grad = ctx.createLinearGradient(0, 0, 256, 512);
  grad.addColorStop(0, 'rgba(255,255,255,0.42)');
  grad.addColorStop(0.35, 'rgba(186,230,253,0.12)');
  grad.addColorStop(0.55, 'rgba(255,255,255,0.28)');
  grad.addColorStop(1, 'rgba(125,211,252,0.08)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 256, 512);
  return new THREE.CanvasTexture(c);
}

export class ExplodedPanelInspector {
  constructor(containerId, opts = {}) {
    this.container = document.getElementById(containerId);
    if (!this.container) return;

    this.onProgressChange = opts.onProgressChange || null;
    this.onLayerSelect = opts.onLayerSelect || null;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color('#071124');

    const w = this.container.clientWidth || 720;
    const h = this.container.clientHeight || 480;

    this.camera = new THREE.PerspectiveCamera(38, w / h, 0.1, 100);
    this.camera.position.set(4.6, 3.2, 5.2);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(w, h);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.18;
    this.container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.065;
    this.controls.minDistance = 2.8;
    this.controls.maxDistance = 9.5;
    this.controls.autoRotate = true;
    this.controls.autoRotateSpeed = 0.7;

    this.renderer.domElement.addEventListener('pointerdown', () => {
      this.controls.autoRotate = false;
    });

    this.zoomLinked = true;
    this.manualTarget = 0.45;
    this.currentExplosion = 0.0;
    this.selectedLayerId = null;
    this.layerGroups = {};

    this._setupLights();
    this._buildPanelLayers();

    window.addEventListener('resize', () => this.resize());
    this._animate = this._animate.bind(this);
    requestAnimationFrame(this._animate);
  }

  _setupLights() {
    this.scene.add(new THREE.AmbientLight('#CBD5E1', 0.8));

    const keyLight = new THREE.DirectionalLight('#FFF7ED', 2.4);
    keyLight.position.set(6, 10, 7);
    this.scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight('#38BDF8', 1.4);
    rimLight.position.set(-7, 5, -6);
    this.scene.add(rimLight);

    const warmUnder = new THREE.PointLight('#F59E0B', 1.0, 18);
    warmUnder.position.set(0, -4, 3);
    this.scene.add(warmUnder);
  }

  _buildPanelLayers() {
    const PW = 1.95; // visual width (1.134m scaled)
    const PL = 3.85; // visual length (2.278m scaled)
    const root = new THREE.Group();
    this.scene.add(root);

    // 1. Anodized Aluminum Outer Frame (4 hollow mitered rails)
    const frameGroup = new THREE.Group();
    const frameMat = new THREE.MeshStandardMaterial({
      color: '#E2E8F0',
      metalness: 0.82,
      roughness: 0.25,
    });
    const railW = 0.075;
    const railH = 0.11;
    const topRail = new THREE.Mesh(new THREE.BoxGeometry(PW, railH, railW), frameMat.clone());
    topRail.position.z = -PL / 2 + railW / 2;
    const botRail = new THREE.Mesh(new THREE.BoxGeometry(PW, railH, railW), frameMat.clone());
    botRail.position.z = PL / 2 - railW / 2;
    const leftRail = new THREE.Mesh(new THREE.BoxGeometry(railW, railH, PL - railW * 2), frameMat.clone());
    leftRail.position.x = -PW / 2 + railW / 2;
    const rightRail = new THREE.Mesh(new THREE.BoxGeometry(railW, railH, PL - railW * 2), frameMat.clone());
    rightRail.position.x = PW / 2 - railW / 2;
    frameGroup.add(topRail, botRail, leftRail, rightRail);
    this._registerLayer(root, 'frame', frameGroup);

    // 2. Tempered AR Solar Glass
    const glassGroup = new THREE.Group();
    const glassMat = new THREE.MeshPhysicalMaterial({
      color: '#BAE6FD',
      map: createGlassSheenTexture(),
      transparent: true,
      opacity: 0.36,
      roughness: 0.06,
      metalness: 0.1,
      clearcoat: 1.0,
      side: THREE.DoubleSide,
    });
    const glassMesh = new THREE.Mesh(new THREE.BoxGeometry(PW - 0.12, 0.025, PL - 0.12), glassMat);
    const glassEdge = new THREE.LineSegments(
      new THREE.EdgesGeometry(glassMesh.geometry),
      new THREE.LineBasicMaterial({ color: '#7DD3FC', transparent: true, opacity: 0.65 })
    );
    glassGroup.add(glassMesh, glassEdge);
    this._registerLayer(root, 'glass', glassGroup);

    // 3. Top EVA Film
    const evaTopGroup = new THREE.Group();
    const evaMat = new THREE.MeshStandardMaterial({
      color: '#E0F2FE',
      transparent: true,
      opacity: 0.24,
      roughness: 0.35,
    });
    const evaTop = new THREE.Mesh(new THREE.BoxGeometry(PW - 0.14, 0.014, PL - 0.14), evaMat.clone());
    evaTopGroup.add(evaTop);
    this._registerLayer(root, 'eva_top', evaTopGroup);

    // 4. 144 Half-Cut Monocrystalline Silicon Cells
    const cellsGroup = new THREE.Group();
    const cellTex = createDetailedHalfCutTexture();
    const cellTopMat = new THREE.MeshStandardMaterial({
      map: cellTex,
      metalness: 0.58,
      roughness: 0.18,
    });
    const cellSideMat = new THREE.MeshStandardMaterial({ color: '#0F172A', metalness: 0.4, roughness: 0.5 });
    const cellsMesh = new THREE.Mesh(
      new THREE.BoxGeometry(PW - 0.15, 0.028, PL - 0.15),
      [cellSideMat, cellSideMat, cellTopMat, cellSideMat, cellSideMat, cellSideMat]
    );
    cellsGroup.add(cellsMesh);
    this._registerLayer(root, 'cells', cellsGroup);

    // 5. Bottom EVA Film
    const evaBotGroup = new THREE.Group();
    const evaBot = new THREE.Mesh(new THREE.BoxGeometry(PW - 0.14, 0.014, PL - 0.14), evaMat.clone());
    evaBotGroup.add(evaBot);
    this._registerLayer(root, 'eva_bot', evaBotGroup);

    // 6. White Insulating Backsheet (Tedlar / PVDF)
    const backGroup = new THREE.Group();
    const backMat = new THREE.MeshStandardMaterial({
      color: '#F1F5F9',
      roughness: 0.65,
      metalness: 0.05,
    });
    const backMesh = new THREE.Mesh(new THREE.BoxGeometry(PW - 0.13, 0.022, PL - 0.13), backMat);
    backGroup.add(backMesh);
    this._registerLayer(root, 'backsheet', backGroup);

    // 7. IP68 Junction Box + MC4 Cables + Aluminum Mounting Rails
    const jboxGroup = new THREE.Group();
    const darkPlastic = new THREE.MeshStandardMaterial({ color: '#1E293B', roughness: 0.5, metalness: 0.2 });
    const boxMesh = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.12, 0.34), darkPlastic);
    boxMesh.position.set(0, -0.04, -0.75);

    const railMat = new THREE.MeshStandardMaterial({ color: '#94A3B8', metalness: 0.78, roughness: 0.3 });
    const rail1 = new THREE.Mesh(new THREE.BoxGeometry(PW + 0.35, 0.07, 0.09), railMat);
    rail1.position.set(0, -0.14, -0.95);
    const rail2 = new THREE.Mesh(new THREE.BoxGeometry(PW + 0.35, 0.07, 0.09), railMat);
    rail2.position.set(0, -0.14, 0.95);

    const cableRed = new THREE.Mesh(
      new THREE.CylinderGeometry(0.018, 0.018, 0.55, 8),
      new THREE.MeshStandardMaterial({ color: '#DC2626', roughness: 0.5 })
    );
    cableRed.rotation.z = Math.PI / 2;
    cableRed.position.set(0.45, -0.05, -0.72);

    const cableBlk = new THREE.Mesh(
      new THREE.CylinderGeometry(0.018, 0.018, 0.55, 8),
      new THREE.MeshStandardMaterial({ color: '#0F172A', roughness: 0.5 })
    );
    cableBlk.rotation.z = Math.PI / 2;
    cableBlk.position.set(-0.45, -0.05, -0.72);

    jboxGroup.add(boxMesh, rail1, rail2, cableRed, cableBlk);
    this._registerLayer(root, 'jbox', jboxGroup);

    // Slight architectural presentation tilt
    root.rotation.x = 0.16;
  }

  _registerLayer(parent, id, group) {
    const meta = PANEL_LAYERS_META.find((m) => m.id === id);
    group.userData = { id, baseY: 0, maxOffset: meta ? meta.yOffset : 0 };
    parent.add(group);
    this.layerGroups[id] = group;
  }

  setManualExplosion(ratio) {
    this.zoomLinked = false;
    this.manualTarget = Math.max(0, Math.min(1, ratio));
  }

  setZoomLinked(enabled) {
    this.zoomLinked = !!enabled;
  }

  highlightLayer(layerId) {
    this.selectedLayerId = layerId;
    Object.entries(this.layerGroups).forEach(([id, grp]) => {
      const active = id === layerId;
      grp.traverse((obj) => {
        if (obj.isMesh && obj.material) {
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
          mats.forEach((m) => {
            if ('emissive' in m) {
              m.emissive = new THREE.Color(active ? '#F59E0B' : '#000000');
              m.emissiveIntensity = active ? 0.45 : 0.0;
            }
          });
        }
      });
    });

    if (layerId && this.currentExplosion < 0.45) {
      this.setManualExplosion(0.85);
    }
    if (this.onLayerSelect) {
      const meta = PANEL_LAYERS_META.find((m) => m.id === layerId);
      if (meta) this.onLayerSelect(meta);
    }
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

  _animate() {
    requestAnimationFrame(this._animate);
    if (this.controls) this.controls.update();

    let target = this.manualTarget;
    if (this.zoomLinked && this.controls) {
      const dist = this.camera.position.distanceTo(this.controls.target);
      // Zooming closer (6.8 -> 3.6) smoothly explodes all 7 panel layers!
      target = Math.max(0, Math.min(1, (6.8 - dist) / 3.2));
    }

    this.currentExplosion += (target - this.currentExplosion) * 0.1;

    Object.values(this.layerGroups).forEach((grp) => {
      grp.position.y = grp.userData.maxOffset * this.currentExplosion;
    });

    if (this.onProgressChange) {
      this.onProgressChange(this.currentExplosion);
    }

    this.renderer.render(this.scene, this.camera);
  }
}

export { PANEL_LAYERS_META };

// Auto-mount if dedicated landing container exists
window.addEventListener('DOMContentLoaded', () => {
  const host = document.getElementById('panelExplodeCanvas');
  if (!host) return;

  const slider = document.getElementById('explodeSlider');
  const pctBadge = document.getElementById('explodePctBadge');
  const btnToggle = document.getElementById('btnToggleExplode');
  const btnZoomMode = document.getElementById('btnZoomLinkMode');
  const specTitle = document.getElementById('layerSpecTitle');
  const specThick = document.getElementById('layerSpecThick');
  const specDesc = document.getElementById('layerSpecDesc');
  const listEl = document.getElementById('panelLayersList');

  const inspector = new ExplodedPanelInspector('panelExplodeCanvas', {
    onProgressChange(p) {
      const pct = Math.round(p * 100);
      if (pctBadge) pctBadge.textContent = `%${pct} Ayrık`;
      if (slider && inspector.zoomLinked) slider.value = String(pct);
    },
    onLayerSelect(meta) {
      if (specTitle) specTitle.textContent = meta.name;
      if (specThick) specThick.textContent = meta.thickness;
      if (specDesc) specDesc.textContent = meta.role;
    },
  });

  window.solarPanelInspector = inspector;

  if (listEl) {
    listEl.innerHTML = '';
    PANEL_LAYERS_META.forEach((m) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'layer-item-btn';
      btn.innerHTML = `<strong>${m.name}</strong><span>${m.thickness}</span>`;
      btn.addEventListener('click', () => {
        listEl.querySelectorAll('.layer-item-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        inspector.highlightLayer(m.id);
        if (btnZoomMode) btnZoomMode.classList.remove('active');
      });
      listEl.appendChild(btn);
    });
  }

  if (slider) {
    slider.addEventListener('input', () => {
      inspector.setManualExplosion(parseFloat(slider.value) / 100);
      if (btnZoomMode) btnZoomMode.classList.remove('active');
    });
  }

  if (btnToggle) {
    btnToggle.addEventListener('click', () => {
      const next = inspector.currentExplosion > 0.5 ? 0.0 : 1.0;
      inspector.setManualExplosion(next);
      if (slider) slider.value = String(Math.round(next * 100));
      if (btnZoomMode) btnZoomMode.classList.remove('active');
    });
  }

  if (btnZoomMode) {
    btnZoomMode.addEventListener('click', () => {
      inspector.setZoomLinked(true);
      btnZoomMode.classList.add('active');
    });
  }
});
