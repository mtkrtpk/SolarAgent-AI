# SolarAgent AI — 6.5–8 Dakikalık Final Video Çekim & Konuşma Rehberi

**Dersler:** SE423 (*Introduction to Agentic AI*) & IE344 (*Startup Projects in Engineering*)  
**Öğrenci:** Muhammed Taha Karatopak (230209808) — Dr. Faezeh Rohani  
**Hedef Süre:** **6.5 – 8 dakika** *(Şablon kuralı: 5–10 dk)*  
**YouTube Ayarı:** **Liste Dışı (`Unlisted`)** *(Gizli/Private seçme!)*

---

## 1. Çekimden Önce 2 Dakikalık Hazırlık
1. `SolarAgent_Baslat.command` dosyasına çift tıkla *(sunucu `http://127.0.0.1:8000` adresinde açılır)*.
2. Tarayıcıda **3 sekmeyi** yan yana önceden aç:
   - **Sekme 1:** `http://127.0.0.1:8000` (Ana Sayfa)
   - **Sekme 2:** `http://127.0.0.1:8000/studio.html` (3D Mühendislik & TKGM Stüdyosu)
   - **Sekme 3:** `http://127.0.0.1:8000/admin.html` (Admin / Onay Sohbet & CRM Portalı)
3. `SolarAgent_AI_Presentation.pdf` dosyasını Mac'te **Önizleme (Preview)** ile açıp **`Cmd + Ctrl + F`** ile tam ekran yap *(Slayt 1'de dursun)*.
4. **`Cmd + Shift + 5`** → Tüm Ekranı Kaydet → Seçenekler'den **Mikrofon** açık olsun → **Kaydet**.

---

## 2. Sahne Sahne Çekim Akışı & Konuşma Metni

### SAHNE 1 | 0:00 – 1:45 — Giriş, Problem & Mimari *(Sunum Slayt 1 → 5)*
- **Slayt 1 (Kapak):**
  > "Hello Dr. Rohani. I am Muhammed Taha Karatopak, student ID 230209808. Today I am presenting SolarAgent AI for both SE423 and IE344—a hybrid multi-agent 3D solar EPC design and B2B SaaS platform."
- **Slayt 2 (Problem & Çözüm):**
  > "In Turkey, solar EPC companies spend 3 to 5 business days manually reading electricity bills, looking up irregular TKGM land parcels, laying out panels in AutoCAD, sizing transformers, and preparing quotes—even though 70% of leads never convert. SolarAgent AI compresses this entire workflow into under 2 seconds."
- **Slayt 3 (SE423 Mimari Diyagram — Okla 5 ajanı göster):**
  > "For SE423, we built a LangGraph Supervisor-Worker architecture with 5 specialized agents: BillParser, SolarAPI using live EU PVGIS v5.2, GeometryCAD using deterministic Shapely and ezdxf, Financial using ReportLab, and Summarizer. Crucially, LLMs are strictly bounded to bill vision and narrative summaries—all geometry, electrical sizing, and financial math run in 100% deterministic Python with zero hallucination."
- **Slayt 4 (IE344 Saha Keşfi):**
  > "For IE344, we demonstrated our early prototype to a real Turkish solar EPC firm and iterated directly on their field feedback—adding 550 to 700 Watt panels, 25,000-panel capacity, multi-parcel Tevhid merging, 3D gable roofs, real terrain slope, legal transformer and cable routing, and Admin-Sales role controls."
- **Slayt 5 (Canlı Demo Geçişi — `Cmd + Tab` ile tarayıcıya geç!):**
  > "Now let's switch to the live web platform."

---

### SAHNE 2 | 1:45 – 2:30 — Ana Sayfa & 3D Panel Anatomisi *(Tarayıcı Sekme 1)*
- **Ekranda Yapacakların:**
  1. Ana sayfada yavaşça aşağı kaydır → **3–5 İş Günü vs 2 Dakika** bölümünü göster.
  2. **3D Panel Anatomisi** bölümünde fare tekerleğiyle yakınlaştırıp **550W panelin 7 katmanını 3D patlat**, 1 katmana tıkla.
  3. Alttaki **5 Ajan** şemasını gösterip **Sekme 2 (`studio.html`)**'ye geç.
- **Konuşma:**
  > "Here is our corporate landing page. Customers can even inspect a 7-layer 550W N-Type PV module in interactive 3D right in the browser, and see how our 5 LangGraph agents collaborate."

---

### SAHNE 3 | 2:30 – 4:15 — Canlı TKGM Çoklu Parsel, 3D Topoğrafya & Trafo/Kablo *(Sekme 2: Studio)*
- **Ekranda Yapacakların:**
  1. Sağ üstteki örnek menüsünden **Örnek 2 (Konya Karatay TKGM 19410/10 — 24.5 Dönüm)** seç *(veya sol `1 Saha & TKGM` sekmesinde canlı İl/İlçe seçip `Parseli Getir` + `+ Yanına Ekle` ile çoklu parsel göster)*.
  2. Üst şeritteki **PVGIS Güneş Açıları, Isı Kaybı % ve Copernicus DEM Arazi Eğimi (`% eğim` & yamaç yönü)** değerlerini fareyle işaret et.
  3. 3D sahneyi döndür, **`Eğim 2.5×`** butonuna bas, alttaki **güneş saat slider'ını** oynat *(Yaz → Kış gölgesi)*.
  4. Parsel içindeki **3D Beton Trafo Köşkünü** (7m kuzey gölge boşluğu), sarı **İnvertörleri** ve parsel içi **AC Kabloları** göster.
- **Konuşma:**
  > "In the 3D Engineering Studio, we fetch real irregular cadastral polygons from Turkey's official TKGM API—and engineers can even merge adjacent parcels (Tevhid). Notice we pull live EU PVGIS irradiance and thermal loss, plus Copernicus DEM satellite elevation to render the real 3D sloped terrain. Our engine automatically selects the optimal 2P/2L/1P table layout, removes uneconomical orphan stubs, and places the 34.5/0.4 kV transformer kiosk and AC cable trenches strictly inside the legal parcel boundary with a 7-meter northern winter shadow buffer."

---

### SAHNE 4 | 4:15 – 5:25 — 3D Beşik Çatı, AutoCAD, SLD, PDF & AI Asistan Botu *(Sekme 2: Studio)*
- **Ekranda Yapacakların:**
  1. Üstten **Örnek 1 (Fabrika)** veya **Örnek 3 (İzmir Depo)** seç → sol menüde **`3 Mühendislik`** sekmesinde **`Beşik (Üçgen)`** çatıya bas → 3D'de üçgen çatıya paralel panelleri ve dışarıda zemindeki trafoyu göster.
  2. **`2D AutoCAD Paftası`** → **`Tek Hat (SLD), BoM & ROI`** sekmelerini göster.
  3. Sağ üstten **`AutoCAD (.dxf)`** ve **`Teklif Raporu (.pdf)`** butonlarını göster *(PDF'i 3 saniye açıp kapatabilirsin)*.
  4. Sağ alttaki **`☀ AI Mühendis Asistan`** balonunu aç → **"Bu projede trafo ve OG hücre seçimi nasıl yapıldı?"** çipine tıkla → aktif projenin gerçek kWp/trafo cevabını göster, kapat.
- **Konuşma:**
  > "For rooftops, engineers can switch between Flat, Triangular Gable, and Shed 3D roofs—and notice the heavy transformer sits outside on ground level so zero roof panels are lost. In one click we inspect the 2D AutoCAD blueprint, an IEC 60617 Single-Line Diagram, the full Bill of Materials, and download layered .dxf and white-label .pdf proposals. On the bottom right, our context-aware AI Engineering Assistant answers technical questions grounded strictly in the active plant's verified numbers."

---

### SAHNE 5 | 5:25 – 6:40 — B2B SaaS Portalı, Proje İçi Mesajlaşma & Admin Onayı *(Sekme 3: Admin)*
- **Ekranda Yapacakların:**
  1. Giriş ekranında **`Admin`** tek tıkla giriş butonuna bas.
  2. **4 KPI kartı + 2 Chart.js grafiği** + **`Excel / CSV İndir`** butonunu göster.
  3. Projeler tablosunda **`💬 Onayla`** butonuna tıkla → Satıcı ve Mühendisin yazışmasını göster → kısa not yazıp **`✅ Teklifi Onayla`** butonuna bas.
  4. **`Şirket Fiyat, Kur & Katalog`** sekmesinde White-Label Logo, `USD/TRY`, 7 kademeli `$/kWp` ve **`%8` Satış İndirim Limiti**'ni göster.
  5. **`Ekip & Kullanıcı Yönetimi`** ve **`Sistem Denetim Kayıtları`** sekmelerine kısaca tıkla.
- **Konuşma:**
  > "For IE344 commercialization, we built a B2B SaaS portal backed by SQLite, PBKDF2-SHA256 hashing, and strict Role-Based Access Control for Admin, Engineer, and Sales roles. Notice our internal project messaging and approval workflow: Sales reps and Engineers cannot self-approve contracts—they submit proposals with notes into the project thread, and only the Admin can review the discussion and click Final Approve or Request Revision. Admins also control live USD/TRY rates, scale-tiered $/kWp pricing, white-label PDF logos, team accounts, and security audit logs."

---

### SAHNE 6 | 6:40 – 7:30 — İş Modeli, Test Sonuçları & Aktif Startup Kapanışı *(`Cmd + Tab` → Slayt 6 & 7)*
- **Slayt 6 (İş Modeli & RBAC):**
  > "Our B2B SaaS model targets Turkey's 1,200+ licensed solar EPC firms with three tiers—Starter at $149, Pro EPC at $349, and Enterprise at $799 per month—saving over 120 engineering hours per month per company."
- **Slayt 7 (Benchmark & Aktif Startup Kapanışı):**
  > "Finally, our automated benchmark passed 5 out of 5 real Turkish industrial scenarios with 100% valid DXF and PDF outputs in under 1.3 seconds, and all 8 B2B security, approval chat, and AI assistant tests passed. Most importantly, SolarAgent AI is not just a semester project—it is an active startup initiative currently under continuous development and in live field validation and pilot discussions with a practicing Turkish solar EPC firm. Thank you for watching!"

---

## 3. Çekim Bittikten Sonra (STIX Teslimi)
1. Videoyu YouTube'a yükle → Görünürlük: **Liste Dışı (`Unlisted`)** seç *(Gizli/Private seçme!)*.
2. YouTube linkini kopyalayıp rapordaki `Presentation video` satırına ekle (veya bana at, ben 10 saniyede tüm `.docx` ve `.pdf` raporlara gömeyim) → STIX'e yükle!
