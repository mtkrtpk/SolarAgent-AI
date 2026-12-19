# ☀️ SolarAgent AI — Master Plan & Uygulama Spesifikasyonu

**Öğrenci:** Muhammed Taha Karatopak (230209808) — Bireysel Proje  
**Dersler:** SE423 (Introduction to Agentic AI) & IE344 (Startup Projects in Engineering)  
**Son Teslim:** 25 Aralık 2026, 23:59 (STIX)

---

## 🎯 1. Temel Strateji (Minimum Token, Maksimum Kalite, Sıfır Geri Dönüş)
- **Tek Uygulama, İki Rapor:** Sadece 1 tane temiz, çalışan web uygulaması (`SolarAgent AI`) geliştirilecek.
- **Akıllı İş Bölümü (LLM vs Python):**
  - **LLM (Gemini / OpenAI):** Sadece fatura görselinden/PDF'inden veri çıkarma (Vision -> JSON) ve ajan yönlendirme/özetleme işini yapacak.
  - **Deterministik Python:** Güneş verisi (`PVGIS API`), çatı panel yerleşimi (`Shapely`), SolidWorks/AutoCAD çizimi (`ezdxf`) ve finans/ROI hesapları (`ReportLab`) saf Python ile yapılacak. **Böylece hem sıfır matematiksel halüsinasyon olur hem de token maliyeti çok düşük kalır.**
- **Hata/Offline Koruması:** API anahtarı yoksa veya internet kesilirse demo sunumu bozulmasın diye gerçekçi örnek fatura ve güneş verisi fallback'i bulunacak.

---

## 📁 2. Hedef Dosya Yapısı (`solar_agent_project/`)
```text
solar_agent_project/
├── app.py                      # Streamlit arayüzü (tek komutla çalışır)
├── requirements.txt            # Bağımlılıklar
├── .env.example                # API key şablonu
├── agents/
│   ├── __init__.py
│   ├── state.py                # Pydantic veri modelleri & LangGraph State
│   ├── supervisor.py           # LangGraph Supervisor-Worker akışı
│   ├── bill_parser.py          # Vision ile fatura okuma + JSON doğrulama
│   ├── solar_api.py            # PVGIS REST API güneş radyasyonu aracı
│   ├── geometry_cad.py         # Shapely panel yerleşimi + ezdxf (.dxf) üretimi
│   └── financial.py            # CAPEX, ROI, yıllık tasarruf + PDF teklif üretici
├── assets/
│   └── sample_bills/           # Test ve canlı demo için örnek faturalar
├── tests/
│   └── run_benchmark.py        # Rapor için fatura okuma & hız test scripti
└── final_deliverables/
    ├── SE423_Final_Report.docx # Final_Project_Template.docx formatında
    ├── IE344_Final_Report.docx # Final_Project_Template.docx formatında
    └── VIDEO_SCRIPT.md         # 5-10 dk YouTube video anlatım metni
```

---

## 🗺️ 3. Geri Dönüşsüz 4 Fazlı Yol Haritası

### Faz 1: Ajan Çekirdeği & Araçlar (Backend)
1. `state.py`: Fatura, Çatı, Güneş, Finans ve Ajan Durumu Pydantic modelleri.
2. `bill_parser.py`: Fatura görseli/PDF'ini okuyan Vision fonksiyonu.
3. `solar_api.py`: PVGIS API çağrısı (`https://re.jrc.ec.europa.eu/api/v5_2/PVcalc`).
4. `geometry_cad.py`: Yamuk/çokgen çatı içine %20 kenar/baca payı düşerek 550W panel yerleştiren `shapely` algoritması + `.dxf` çıktısı.
5. `financial.py`: Maliyet, yıllık tasarruf, geri dönüş (ROI) hesabı ve teklif PDF'i.
6. `supervisor.py`: Tüm ajanları `LangGraph` StateGraph üzerinde bağlayan orkestratör.

### Faz 2: Web Arayüzü (Streamlit MVP)
- Sol panel: Fatura yükle (veya hazır örnek fatura seç), konum/enlem-boylam veya çatı köşelerini (poligon) gir / onayla (**Human-in-the-Loop**).
- Orta/Sağ panel: Ajanların adım adım çalışma logu (ReAct akışı), 2D Çatı Panel Yerleşim Çizimi, KPI kartları (Panel Sayısı, kWp, Yıllık Tasarruf, Amortisman Yılı).
- İndirme butonları: **SolidWorks/AutoCAD Çizimi İndir (`.dxf`)** ve **Müşteri Teklif Raporu İndir (`.pdf`)**.

### Faz 3: Test, Diyagram & GitHub
- `run_benchmark.py` ile örnek faturalar üzerinde doğruluk ve hız ölçümü (Raporun `Method` kısmına gerçek tablo koymak için).
- Mimari blok diyagramı ve arayüz ekran görüntülerinin alınması.
- Temiz bir GitHub reposuna yükleme (`App / code link` için).

### Faz 4: Final Raporları & Video
- Hocanın `Final_Project_Template.docx` şablonu bozulmadan doldurularak `SE423` ve `IE344` Word dosyalarının oluşturulması.
- 5–10 dakikalık YouTube "Unlisted" video çekim rehberinin hazırlanması.

---

## 🤖 4. Master Prompt (İstediğin Zaman Kopyalayıp Kullanabileceğin Komut)

> **Kullanım:** Yeni bir adıma geçerken sadece *"Faz 1'i başlat"* veya aşağıdaki Master Prompt'u yapıştırman yeterli:

```text
SolarAgent AI projesini `solar_agent_project/PROJECT_PLAN.md` planına sadık kalarak geliştiriyoruz.
Kurallar:
1. Gereksiz dosya okuma veya tekrar yapma; sadece ilgili fazın dosyalarını temiz ve modüler yaz.
2. LLM'i sadece Vision (fatura okuma) ve özetleme için kullan; geometri (Shapely), DXF (ezdxf), PVGIS API ve finans hesaplarını %100 deterministik Python kodu olarak yaz.
3. API anahtarı yoksa veya ağ erişimi olmazsa uygulamanın çökmemesi için gerçekçi fallback/demo modu ekle.
4. Her faz bitiminde kodu çalıştırıp test et, çalıştığını doğrula ve bir sonraki faza geçmeden kısa özet ver.
Şimdi [FAZ X]'i uygula.
```
