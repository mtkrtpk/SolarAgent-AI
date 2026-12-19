# ☀️ SolarAgent AI — Proje Rehberi ve Hafıza Kartı (Master Guide)

**Öğrenci:** Muhammed Taha Karatopak (230209808)  
**Tarih:** 10 Kasım 2026  
**Dersler:** IE344 (Startup Projects) & SE423 (Introduction to Agentic AI) — Dr. Faezeh Rohani  

> **Bu Belgenin Amacı:** Bu dosya, **SolarAgent AI** projemizin tüm mantığını, hedeflerini, iki ders arasındaki iş bölümünü, mimarisini ve gelecekteki adımlarını tek bir yerde toplamak için hazırlanmıştır. İstediğin zaman bu dosyayı açarak projenin neresinde olduğumuzu ve ne yapacağımızı anında hatırlayabilirsin.

---

## 📌 1. Mevcut Proje (`faturalar`) Güvende mi?
* **EVET, tamamen güvende!** 
* Düğün fotoğraf paylaşım platformu (**Lumina Events - İrem & Muratcan**) dosyalarına, veritabanına veya script'lerine (`baslat.command`, `backend/`, `frontend/`, masa kartları) **hiç dokunulmadı**.
* İstediğin zaman `faturalar` projesine geri dönebilir veya başka bir klasöre taşıyabilirsin. Yeni projenin tüm dosyaları bu izole klasörde (`solar_agent_project/`) tutulmaktadır.

---

## 🚀 2. Projenin Özeti: SolarAgent AI Nedir?
* **Problem:** Güneş Enerjisi Santralleri (GES) kuran mühendislik firmaları (EPC), bir müşteriye (fabrika, çiftlik, depo) ön fizibilite ve fiyat teklifi hazırlamak için **3 ila 5 iş günü** harcıyor. Mühendisler çatıyı **SolidWorks / AutoCAD** programında tek tek elle çizmek, 12 aylık elektrik faturalarını incelemek ve Excel'de amortisman hesabı yapmak zorunda kalıyor. Gelen müşterilerin %70'i teklif aldıktan sonra vazgeçtiği için yüzlerce saatlik mühendislik mesaisi çöpe gidiyor.
* **Çözüm:** **SolarAgent AI**; müşterinin elektrik faturası (PDF/resim) ve çatı konumundan yola çıkarak:
  1. Faturayı okuyan,
  2. Çatıya kaç panel sığacağını ve yönünü (Güney açısı) hesaplayan,
  3. O şehrin güneş radyasyonunu çekip yıllık elektrik üretimini bulan,
  4. Amortisman süresini (kaç yılda parasını çıkarır) hesaplayıp **2 dakikada müşteriye hazır teklif PDF'i** ve mühendise **SolidWorks uyumlu (.dxf) çizim** veren otonom yapay zeka ajan platformudur.

---

## 🎓 3. İki Ders Arasındaki Görev Dağılımı

Her iki ders de **Dr. Faezeh Rohani** tarafından verildiği için tek bir ana ürünü iki farklı açıdan sunuyoruz:

```
                               ┌─────────────────────────────────┐
                               │     Ürün: SolarAgent AI         │
                               └────────────────┬────────────────┘
                                                │
                 ┌──────────────────────────────┴──────────────────────────────┐
                 ▼                                                             ▼
 🏢 IE344 (Startup Projects in Engineering)                     🤖 SE423 (Introduction to Agentic AI)
 • Odak: GİRİŞİM & TİCARİLEŞME                                  • Odak: YAZILIM MÜHENDİSLİĞİ & YAPAY ZEKA
 • Sorusu: "Bu proje nasıl para kazanır?"                       • Sorusu: "Arkadaki ajan mimarisi nasıl çalışır?"
 • Teslimler:                                                   • Teslimler:
   - Midterm Proposal (Pazar ve Problem Analizi)                  - Midterm Proposal (Ajan Mimarisi ve Araçlar)
   - Poster Sunumu                                                - Sistem Blok Şeması (Architecture Diagram)
   - B2B SaaS İş Modeli & Gelir Tablosu                           - Python Kaynak Kodları (GitHub / LangGraph)
   - Final Pitch Day (Yatırımcı Sunumu)                           - Final Teknik Raporu (Akademik Format)
   - Çalışan Canlı MVP Demosu                                     - Ajan Başarım / Hata Değerlendirmesi
```

---

## 📐 4. Sistemin Çalışma Mantığı ve Matematiksel Formülleri

Adama veya hocaya projenin matematiğini anlatırken şu 4 adımı kullanacaksın:

1. **Çatı Alanı & Kapasite:** 
   * Çatının brüt alanının %75-%80'i **Net Kullanılabilir Alan** kabul edilir (kenar rüzgar emniyeti, baca, klima engelleri düşülür).
   * 1 adet 550W fabrika paneli aralıklarıyla ~3 m² yer kaplar.
   * *Örnek:* 1.200 m² çatı × 0.80 = 960 m² net alan ÷ 3 m² = **320 Adet Panel (176 kWp Santral Gücü)**.
2. **Yıllık Elektrik Üretimi (Güneş Verisi):** 
   * PVGIS / NASA API'sinden o şehrin güneş radyasyonu alınır. Türkiye ortalaması: 1 kWp ≈ 1.500 kWh/yıl.
   * *Örnek:* 176 kWp × 1.500 kWh = **Yıllık 264.000 kWh Elektrik Üretimi**.
3. **Yıllık Tasarruf (Fatura Verisi):** 
   * Vision Ajanı faturadan sanayi elektrik birim fiyatını çeker (Örn: 4.20 TL/kWh).
   * *Örnek:* 264.000 kWh × 4.20 TL = **Yılda 1.108.800 TL Elektrik Tasarrufu**.
4. **Yatırım Maliyeti ve Geri Dönüş (Amortisman / ROI):** 
   * Sektör standardı anahtar teslim kurulum maliyeti: ~700 $ / kWp.
   * *Örnek Maliyet:* 176 kWp × 700 $ = 123.200 $ (~4.2 Milyon TL).
   * *Amortisman:* 4.2 Milyon TL ÷ 1.108 Milyon TL = **~3.8 Yılda Sistem Kendini Öder!** (Kalan 21 yıl elektrik bedavadır).

---

## 🛠️ 5. Teknoloji Yığını (Tech Stack)

* **Orkestrasyon & Ajanlar:** Python + `LangGraph` (Supervisor-Worker mimarisi)
* **Fatura Okuma (Vision):** Gemini 1.5 Flash / GPT-4o API (JSON Schema ile hatasız çıkarma)
* **Güneş Verisi:** PVGIS REST API / Open-Meteo Solar API (Ücretsiz ve resmi)
* **Geometrik Yerleşim & CAD:** Python `shapely` (Poligon yerleşimi) + `ezdxf` (SolidWorks/AutoCAD `.dxf` çıktısı üretimi)
* **Kullanıcı Arayüzü (Web):** Streamlit veya modern sade HTML/Tailwind
* **Teklif Raporu:** Python `ReportLab` (Tek tıkla müşteriye özel şık PDF çıktısı)

---

## 🗣️ 6. Hızlı Cevap Rehberi (Ne Zaman Ne Söylenecek?)

* **Görüştüğün GES Firmasındaki Adama:**
  > *"Abi biz sizin SolidWorks'te günlerce elle çizdiğiniz çatı yerleşimini ve Excel'deki teklif hesabını yapay zekaya yaptırıyoruz. Sistem faturayı ve adresi alıyor; 2 dakikada hem müşteriye sunacağınız fiyat teklifi PDF'ini çıkarıyor hem de mühendisleriniz için tek tıkla SolidWorks'e atabileceğiniz `.dxf` çizim dosyasını veriyor."*

* **Hocaya (Dr. Faezeh Rohani):**
  > *"Hocam, bu projede çoklu ajan (Multi-Agent) mimarisini yenilenebilir enerji sektörüne uyguladık. Fatura okuma için Multimodal LLM, meteoroloji API'leri için Tool Calling ve çatı yerleşimi için algoritmik geometri ajanlarını bir Supervisor altında koordine ediyoruz. Aynı zamanda bu sistemi Startup dersimizde gerçek bir GES firmasıyla pilot doğrulamasını yaparak B2B SaaS girişimi olarak ticarileştiriyoruz."*

---

## 📁 7. Bu Klasördeki Hazır Teslim Dosyaları
1. `IE344_Midterm_Proposal_SolarAgent_AI.docx` (Word formatında Startup dersi proposal'ı)
2. `IE344_Midterm_Proposal_SolarAgent_AI.html` (Tarayıcıda açıp tek tıkla PDF yapabileceğin versiyon)
3. `SE423_Midterm_Proposal_SolarAgent_AI.docx` (Word formatında Agentic AI dersi proposal'ı)
4. `SE423_Midterm_Proposal_SolarAgent_AI.html` (Tarayıcıda açıp tek tıkla PDF yapabileceğin versiyon)
5. `PROJE_REHBERI_VE_HAFIZA_KARTI.md` (Şu an okuduğun ana rehber dosyası)

