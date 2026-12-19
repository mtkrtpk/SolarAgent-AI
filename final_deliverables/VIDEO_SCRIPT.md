# 🎬 SolarAgent AI — 6–8 Dakikalık Final Sunum & Demo Videosu Rehberi

**Dersler:** SE423 (*Introduction to Agentic AI*) & IE344 (*Startup Projects in Engineering*)  
**Öğrenci:** Muhammed Taha Karatopak (230209808) — Dr. Faezeh Rohani  
**Hedef Süre:** **6 – 8 dakika** *(Şablon kuralı: 5–10 dk)*  
**Yükleme Ayarı:** YouTube → Görünürlük: **Liste Dışı (`Unlisted`)** *(Gizli/Private seçme!)*

---

## 🛠️ Çekimden Önce 1 Dakikalık Hazırlık
1. Proje klasöründeki **`SolarAgent_Baslat.command`** dosyasına çift tıkla *(sunucu `http://127.0.0.1:8000` adresinde canlı açılır)*.
2. Tarayıcıda şu **3 sekmeyi** önceden hazırla:
   - Sekme 1: `http://127.0.0.1:8000` (Ana Sayfa & 3D Panel Anatomisi)
   - Sekme 2: `http://127.0.0.1:8000/studio.html` (3D Mühendislik & TKGM Stüdyosu)
   - Sekme 3: `http://127.0.0.1:8000/admin.html` (Yönetim & Teklif CRM Portalı)
3. Mac'te **`Cmd + Shift + 5`** ile ekran kaydını başlat *(Mikrofonun açık olduğunu kontrol et!)*.

---

## ⏱️ Dakika Dakika Akış & Konuşma Metni

### 0:00 – 0:50 | Giriş & Problem *(Sekme 1: Ana Sayfa)*
- **Ekranda Göster:** Ana sayfa hero slider → aşağı kaydırıp **3–5 İş Günü vs 2 Dakika** karşılaştırmasını göster.
- **Konuşma (TR / EN):**
  - *EN:* "Hello Dr. Rohani. I am Muhammed Taha Karatopak, student ID 230209808. Today I am presenting **SolarAgent AI** for both SE423 and IE344. In Turkey, solar EPC companies spend 3 to 5 business days manually reading electricity bills, looking up irregular TKGM land parcels, laying out panels in AutoCAD, sizing transformers, and preparing client quotations—even though 70% of leads never sign. SolarAgent AI compresses this entire workflow into under 2 seconds."
  - *TR (Türkçe anlatacaksan):* "Merhaba, ben Muhammed Taha Karatopak. SolarAgent AI, GES mühendislik firmalarının normalde 3–5 iş günü süren keşif, AutoCAD çizim, trafo hesabı ve müşteri teklifi sürecini 2 saniyenin altına indiren çoklu ajan (Multi-Agent) destekli bir B2B SaaS platformu."

### 0:50 – 1:40 | İnteraktif 3D Panel Anatomisi & Çoklu Ajan Mimarisi *(Sekme 1)*
- **Ekranda Göster:** `#panel-anatomisi` bölümüne gel → fare tekerleğiyle yakınlaştırarak **550W panelin 7 katmanını 3D patlat**, 1 katmana tıkla → hemen alttaki **5 Uzman Ajan (LangGraph Supervisor-Worker)** şemasını göster.
- **Konuşma:**
  - *EN:* "Here on the landing page, clients can even inspect a 7-layer 550W N-Type PV module in interactive 3D. Under the hood, we use a **LangGraph Supervisor-Worker** architecture with 5 agents: BillParser, SolarAPI (live EU PVGIS v5.2), GeometryCAD (deterministic Shapely & ezdxf), Financial (ReportLab PDF), and Summarizer. Crucially, LLMs are strictly bounded to bill vision and narrative summaries—all geometry, electrical sizing, and financial math are 100% deterministic Python with zero hallucination."

### 1:40 – 3:30 | Canlı TKGM Çoklu Parsel, 3D Topoğrafya & Trafo/Kablo *(Sekme 2: Studio)*
- **Ekranda Göster:**
  1. `1 Saha & TKGM` sekmesinde canlı İl/İlçe/Mahalle seç *(veya örneklerden **Karatay 19410/10** ya da **Diyarbakır Çınar Ayveri 134/1 + 133/2** getir)*.
  2. Üst şeritteki **PVGIS Güneş Açıları (Yaz/Bahar/Kış), Isı Kaybı % ve Copernicus DEM Arazi Eğimi (`% eğim` & yamaç yönü)** değerlerini göster.
  3. 3D sahneyi fareyle döndür, **`Eğim 2.5×`** butonuna bas, güneş saat slider'ını oynat *(Yaz → Kış gölge simülasyonu)*.
  4. Parsel içindeki **3D Beton Trafo Köşkü (kuzey 7m gölge korumalı)**, sarı **String İnvertörler** ve parsel içi **AC Kablo** hatlarını göster.
- **Konuşma:**
  - *EN:* "Now let's test the live 3D Studio. We fetch real irregular cadastral polygons directly from Turkey's official TKGM API—and following direct field feedback from a real Turkish GES EPC company, engineers can even merge multiple adjacent parcels (Tevhid). Notice our system fetches real Copernicus DEM elevation data to build a 3D sloped terrain, automatically picks the optimal 2P/2L/1P table layout, eliminates uneconomical orphan stubs, and places the 34.5/0.4 kV step-up transformer kiosk and AC cable trenches strictly inside the legal parcel boundary with a 7-meter northern winter shadow buffer."

### 3:30 – 4:40 | 3D Üçgen (Beşik) Çatı, Tek Hat Şeması (SLD), BoM & AutoCAD DXF *(Sekme 2)*
- **Ekranda Göster:**
  1. Üstten **Örnek 1 (Fabrika Çatısı)** veya **Örnek 3 (İzmir Depo)** seç → sol menüde **`3 Mühendislik`** sekmesine geç → **`Beşik (Üçgen)`** çatıya tıkla → 3D'de gerçek üçgen çatıya paralel oturan panelleri ve zemindeki trafoyu göster!
  2. **`2D AutoCAD Paftası`** sekmesine tıkla → zoom yap.
  3. **`Tek Hat (SLD), BoM & ROI`** sekmesine tıkla → otomatik **IEC 60617 Tek Hat Şemasını**, **Malzeme Listesini (BoM)** ve **%0.5/yıl panel yaşlanmalı 25 yıllık nakit akışını** göster.
  4. Sağ üstten **`AutoCAD (.dxf)`** ve **`Teklif Raporu (.pdf)`** indirip PDF'i hızlıca açıp göster *(vektörel 2D CAD çizimi + finansal tablo)*.
  5. Sağ alttaki **`☀ AI Mühendis Asistan`** balonuna tıkla → hazır çiplerden *"Bu projede trafo ve OG hücre seçimi nasıl yapıldı?"* sorusuna basıp botun o anki projenin gerçek kWp/trafo verilerini okuyarak cevap verdiğini göster!
- **Konuşma:**
  - *EN:* "For rooftop projects, engineers can switch between Flat, Triangular Gable, and Shed 3D roofs—and notice the heavy transformer sits outside on ground level so zero roof panels are wasted. In one click we inspect the 2D AutoCAD blueprint, an IEC 60617 Single-Line Diagram, the full Bill of Materials, download layered `.dxf` and branded `.pdf` proposals, and even query our context-aware AI Engineering Assistant on the bottom right, which answers technical questions grounded strictly in the active plant's verified numbers."

### 4:40 – 6:10 | Kurumsal B2B SaaS Portalı: Admin / Mühendis / Satıcı *(Sekme 3: `/admin.html`)*
- **Ekranda Göster:**
  1. Giriş ekranında **`Admin`** tek tıkla giriş butonuna bas.
  2. **4 KPI kartı + 2 canlı Chart.js grafiğini** (Teklif Hunisi & kWp/Bütçe) ve **`Excel / CSV İndir`** butonunu göster.
  3. **`Şirket Fiyat, Kur & Katalog`** sekmesine geç → **White-Label Logo Yükleme**, canlı `USD/TRY` kuru, 7 ölçek kademesinde `$/kWp` fiyatları ve **Satış Maks. İndirim Limiti (`%8`)** alanlarını göster.
  4. **`Ekip & Kullanıcı Yönetimi`** ve **`Sistem Denetim Kayıtları (Audit Trail)`** sekmelerini kısaca göster.
  5. Projeler tablosunda **`💬 Onayla (2)`** butonuna bas → Satıcı ve Mühendisin yazdığı mesajları göster → cevap yazıp **`✅ Teklifi Onayla`** butonuna bas *(sadece Admin resmi sözleşme onayı verebiliyor!)*.
  6. Bir projenin yanındaki **`3D Aç →`** butonuna basıp stüdyoda birebir geri yüklendiğini göster.
- **Konuşma:**
  - *EN:* "For IE344 commercialization, we built a complete B2B SaaS portal backed by SQLite and PBKDF2-SHA256 authentication with strict Role-Based Access Control. Notice our internal project messaging and approval workflow: Sales reps and Engineers cannot self-approve contracts—they submit proposals with notes into the project thread, and only the Admin can review the discussion and click Final Approve or Request Revision, while also managing live USD/TRY rates, $/kWp tiers, and white-label PDF logos."

### 6:10 – 7:00 | Test Sonuçları, Aktif Startup Süreci & Kapanış *(Slayt 7)*
- **Konuşma:**
  - *EN:* "Finally, our automated benchmark passed 5 out of 5 real Turkish industrial scenarios with 100% valid DXF and PDF outputs in under 1.3 seconds, and all 7 B2B security and RBAC tests passed. Most importantly, SolarAgent AI is not just a semester project—it is an active startup initiative currently under continuous development and in live field validation and pilot discussions with a practicing Turkish solar EPC firm. What you saw today is our v4.0 live MVP, and we are actively building toward full cloud deployment. Thank you for watching!"
  - *TR:* "Son olarak tüm otomatik testlerden (5/5 gerçek Türkiye saha senaryosu ve 7/7 B2B güvenlik testi) %100 başarıyla geçtik. En önemlisi, SolarAgent AI sadece bir ders projesi değil; aktif olarak geliştirilmeye devam eden gerçek bir startup girişimi. Şu anda sahada çalışan bir GES EPC firmasıyla canlı doğrulama ve pilot kullanım görüşmelerimiz sürüyor; bugün izlediğiniz v4.0 canlı sürümümüz ve bulut lansmanına doğru büyümeye devam ediyor. İzlediğiniz için teşekkür ederim!"

---

## ✅ Çekim Sonrası 2 Adım
1. Videoyu YouTube'a **Liste Dışı (`Unlisted`)** olarak yükle ve linki kopyala.
2. `final_deliverables/` içindeki `.docx` raporunu Word'de aç, **`Presentation video`** satırındaki `[INSERT UNLISTED YOUTUBE VIDEO LINK BEFORE STIX UPLOAD]` yazısını kendi YouTube linkinle değiştir, kaydet ve STIX'e yükle!
