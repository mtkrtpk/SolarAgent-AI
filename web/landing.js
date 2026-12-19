/* SolarAgent AI — Flagship Landing Page Controller */

(() => {
  'use strict';

  document.addEventListener('DOMContentLoaded', () => {
    const header = document.getElementById('siteHeader');
    const slides = Array.from(document.querySelectorAll('.hero-slide'));
    const dots = Array.from(document.querySelectorAll('.s-dot'));
    let activeIdx = 0;
    let autoTimer = null;

    // 1. Transparent-to-white sticky header on scroll
    const syncHeader = () => {
      header.classList.toggle('scrolled', window.scrollY > 45);
    };
    window.addEventListener('scroll', syncHeader, { passive: true });
    syncHeader();

    // 2. Full-bleed Hero Slider
    function goToSlide(idx) {
      activeIdx = (idx + slides.length) % slides.length;
      slides.forEach((s, i) => s.classList.toggle('active', i === activeIdx));
      dots.forEach((d, i) => d.classList.toggle('active', i === activeIdx));
    }

    function restartAuto() {
      clearInterval(autoTimer);
      autoTimer = setInterval(() => goToSlide(activeIdx + 1), 6500);
    }

    dots.forEach((dot) => {
      dot.addEventListener('click', () => {
        goToSlide(parseInt(dot.dataset.target, 10));
        restartAuto();
      });
    });

    const prevBtn = document.getElementById('btnPrevSlide');
    const nextBtn = document.getElementById('btnNextSlide');
    if (prevBtn) prevBtn.addEventListener('click', () => { goToSlide(activeIdx - 1); restartAuto(); });
    if (nextBtn) nextBtn.addEventListener('click', () => { goToSlide(activeIdx + 1); restartAuto(); });
    restartAuto();

    // 3. Quick-Launch Simulator Dock -> Deep-links straight into /studio.html!
    const form = document.getElementById('quickLaunchForm');
    if (form) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        const mode = document.getElementById('qdMode').value;
        const q = document.getElementById('qdLocation').value.trim();
        const kwh = document.getElementById('qdKwh').value.trim();
        const params = new URLSearchParams();
        params.set('mode', mode);
        if (q) params.set('q', q);
        if (kwh) params.set('kwh', kwh);
        window.location.href = `/studio.html?${params.toString()}`;
      });
    }

    // 4. Scroll Reveal Observer
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) entry.target.classList.add('in-view');
        });
      },
      { threshold: 0.1 }
    );
    document.querySelectorAll('.reveal').forEach((el) => observer.observe(el));

    // 5. Corporate Legal Notice Dialog (KVKK, Terms, Cookies)
    const legalDocs = {
      kvkk: {
        title: 'KVKK Aydınlatma Metni (6698 Sayılı Kanun)',
        html: '<p><strong>SolarAgent AI</strong> platformuna yüklenen elektrik faturaları ve TKGM parsel dosyaları yalnızca güneş enerjisi ön fizibilite, 3D yerleşim ve teklif PDF/DXF çıktılarının üretilmesi amacıyla geçici oturum belleğinde işlenir.</p><p>Verileriniz üçüncü taraf reklam ağlarıyla paylaşılmaz; tarayıcı oturumu kapatıldığında geçici dosyalar sunucuda saklanmaz. Sorularınız için platform yöneticisi <strong>Muhammed Taha Karatopak</strong> ile iletişime geçebilirsiniz.</p>',
      },
      terms: {
        title: 'Kullanım Koşulları & Mühendislik Bilgilendirmesi',
        html: '<p>SolarAgent AI tarafından üretilen 3D yerleşimler, AutoCAD (.dxf) paftaları, Tek Hat Şemaları (SLD), Malzeme Listeleri (BoM) ve finansal ROI tahminleri <strong>ön fizibilite ve teklif hazırlık</strong> amaçlıdır.</p><p>Resmi TEDAŞ / EDAŞ uygulama projeleri, statik zemin etüdü ve şebeke bağlantı onayları yetkili elektrik ve inşaat mühendislerinin saha kontrolü ile kesinleştirilmelidir.</p>',
      },
      cookies: {
        title: 'Çerez Politikası',
        html: '<p>SolarAgent AI reklam veya üçüncü taraf izleme çerezi kullanmaz. Yalnızca harita ve 3D mühendislik stüdyosunun sorunsuz çalışması için gerekli teknik tarayıcı önbelleği kullanılır.</p>',
      },
    };
    const legalDlg = document.getElementById('legalDialog');
    const legalTitle = document.getElementById('legalDialogTitle');
    const legalBody = document.getElementById('legalDialogBody');
    const closeLegal = document.getElementById('btnCloseLegal');
    if (legalDlg && legalTitle && legalBody) {
      document.querySelectorAll('.legal-link').forEach((btn) => {
        btn.addEventListener('click', () => {
          const doc = legalDocs[btn.dataset.legal];
          if (!doc) return;
          legalTitle.textContent = doc.title;
          legalBody.innerHTML = doc.html;
          legalDlg.showModal();
        });
      });
      if (closeLegal) closeLegal.addEventListener('click', () => legalDlg.close());
      legalDlg.addEventListener('click', (e) => { if (e.target === legalDlg) legalDlg.close(); });
    }
  });
})();
