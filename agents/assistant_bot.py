"""Context-aware SolarAgent AI Conversational Engineering & Sales Assistant (Hybrid LLM + Deterministic Engine)."""

from __future__ import annotations

import os
from typing import Any, Optional


def _fmt_tr(val: float, decimals: int = 0) -> str:
    if decimals == 0:
        return f"{int(round(val)):,}".replace(",", ".")
    s = f"{val:,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def _extract_context_facts(ctx: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not ctx or not isinstance(ctx, dict):
        return {"has_project": False}

    geom = ctx.get("geometry_result") or {}
    fin = ctx.get("financial_result") or {}
    solar = ctx.get("solar_data") or {}
    bill = ctx.get("bill_data") or {}
    terrain = ctx.get("terrain_data") or {}

    kwp = float(geom.get("system_kwp") or ctx.get("system_kwp") or 0.0)
    if kwp <= 0:
        return {"has_project": False}

    inst = geom.get("installation_type") or ctx.get("installation_type") or "rooftop"
    return {
        "has_project": True,
        "is_land": inst == "land_parcel",
        "city": bill.get("city") or ctx.get("city") or "Konya",
        "customer": bill.get("subscriber_name") or ctx.get("customer_name") or "Müşteri Tesisi",
        "gross_area_m2": float(geom.get("gross_area_m2") or ctx.get("gross_area_m2") or 0.0),
        "usable_area_m2": float(geom.get("usable_area_m2") or 0.0),
        "panel_count": int(geom.get("panel_count") or ctx.get("panel_count") or 0),
        "panel_watt_p": int(geom.get("panel_watt_p") or ctx.get("panel_watt_p") or 550),
        "system_kwp": kwp,
        "inverter_kw_ac": float(geom.get("inverter_kw_ac") or ctx.get("inverter_kw_ac") or 0.0),
        "inverter_summary": geom.get("inverter_summary") or "",
        "transformer_kva": int(geom.get("transformer_kva") or ctx.get("transformer_kva") or 0),
        "transformer_summary": geom.get("transformer_summary") or "",
        "mv_cells_summary": geom.get("mv_cells_summary") or "",
        "lv_current_a": float(geom.get("lv_current_a") or 0.0),
        "mv_current_a": float(geom.get("mv_current_a") or 0.0),
        "table_layout": geom.get("table_layout") or "AUTO",
        "roof_type": geom.get("roof_type") or "flat",
        "annual_kwh": float(fin.get("annual_production_kwh") or ctx.get("annual_production_kwh") or 0.0),
        "annual_savings_tl": float(fin.get("annual_savings_tl") or 0.0),
        "capex_usd": float(fin.get("capex_usd") or ctx.get("capex_usd") or 0.0),
        "capex_tl": float(fin.get("capex_tl") or ctx.get("capex_tl") or 0.0),
        "capex_per_kwp": float(fin.get("capex_usd_per_kwp") or 0.0),
        "payback_years": float(fin.get("payback_years") or ctx.get("payback_years") or 0.0),
        "roi_25y_pct": float(fin.get("roi_25y_pct") or 0.0),
        "co2_tons": float(fin.get("co2_offset_tons") or 0.0),
        "pvgis_kwh_kwp": float(solar.get("yearly_kwh_per_kwp") or 1450.0),
        "temp_loss_pct": float(solar.get("temp_loss_pct") or -8.5),
        "opt_tilt_deg": float(solar.get("optimal_tilt_deg") or 30.0),
        "avg_slope_pct": float(terrain.get("avg_slope_pct") or 0.0),
        "aspect_label": terrain.get("aspect_label_tr") or "",
    }


def _try_llm_reply(
    user_msg: str,
    facts: dict[str, Any],
    history: list[dict[str, str]],
    page: str,
) -> Optional[str]:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not gemini_key and not openai_key:
        return None

    ctx_block = "Aktif açık proje yok (kullanıcı genel platformda)."
    if facts.get("has_project"):
        s_type = "Arazi GES" if facts["is_land"] else f"Çatı GES ({facts['roof_type']})"
        ctx_block = (
            f"AKTİF DOĞRULANMIŞ PROJE VERİLERİ (Asla sayı uydurma, sadece bu sayıları kullan):\n"
            f"- Müşteri / Şehir: {facts['customer']} ({facts['city']}) | Tip: {s_type}\n"
            f"- Saha Alanı: {_fmt_tr(facts['gross_area_m2'], 1)} m² | Panel: {_fmt_tr(facts['panel_count'])} × {facts['panel_watt_p']} Wp\n"
            f"- Kurulu Güç: {_fmt_tr(facts['system_kwp'], 2)} kWp DC / {_fmt_tr(facts['inverter_kw_ac'], 1)} kW AC ({facts['inverter_summary']})\n"
            f"- Trafo & OG: {facts['transformer_summary'] or 'AG Direkt Bağlantı'} | Hücreler: {facts['mv_cells_summary']}\n"
            f"- PVGIS Üretim: {_fmt_tr(facts['annual_kwh'])} kWh/yıl ({_fmt_tr(facts['pvgis_kwh_kwp'], 1)} kWh/kWp, ısı kaybı %{facts['temp_loss_pct']})\n"
            f"- Yatırım & ROI: ${_fmt_tr(facts['capex_usd'])} (~{_fmt_tr(facts['capex_tl'])} TL) | Amortisman: {facts['payback_years']} yıl"
        )

    sys_prompt = (
        "Sen SolarAgent AI platformunun Kıdemli GES (Güneş Enerji Santrali) Mühendis ve Satış Asistanısın. "
        "Kısa, net, teknik olarak doğru ve Türkçe cevap ver (en fazla 4-6 cümle veya maddeli). "
        "Sayısal verilerde kesinlikle halüsinasyon yapma; yalnızca verilen doğrulanmış proje verilerini kullan.\n\n"
        f"Bulunulan Sayfa: {page}\n{ctx_block}"
    )

    recent_hist = "\n".join(
        f"{'Kullanıcı' if h.get('role') == 'user' else 'Asistan'}: {h.get('content', '')[:300]}"
        for h in (history or [])[-4:]
    )
    full_prompt = f"{sys_prompt}\n\nÖnceki Konuşma:\n{recent_hist}\n\nKullanıcı Sorusu: {user_msg}"

    if gemini_key:
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", google_api_key=gemini_key, temperature=0.2)
            res = llm.invoke(full_prompt)
            txt = (res.content if isinstance(res.content, str) else str(res.content)).strip()
            if txt:
                return txt
        except Exception:
            pass

    if openai_key:
        try:
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(model="gpt-4o-mini", api_key=openai_key, temperature=0.2)
            res = llm.invoke(full_prompt)
            txt = (res.content if isinstance(res.content, str) else str(res.content)).strip()
            if txt:
                return txt
        except Exception:
            pass

    return None


def _deterministic_engineering_reply(user_msg: str, facts: dict[str, Any], page: str) -> str:
    q = (user_msg or "").lower()
    has_p = bool(facts.get("has_project"))

    # 1. Transformer / Kiosk / MV / AC-DC questions
    if any(k in q for k in ("trafo", "köşk", "kva", "og ", "ag ", "orta gerilim", "hücre", "enh")):
        if has_p:
            if facts["transformer_kva"] > 0:
                loc_note = (
                    "Arazi GES olduğu için trafo köşkü **parsel sınırları içinde** ve arkadaki panellere gölge yapmaması için **7m kuzey kış gölge tamponuyla** yerleştirildi."
                    if facts["is_land"]
                    else "Çatı GES olduğu için çatı statiğini zorlamamak ve hiç panel kaybetmemek adına trafo köşkü **bina dış cephesinde zemine** konumlandırıldı."
                )
                return (
                    f"Aktif **{facts['city']}** projesinde **{_fmt_tr(facts['inverter_kw_ac'], 0)} kW AC** invertör gücüne %15 TEDAŞ emniyet payı uygulanarak "
                    f"**{facts['transformer_summary']}** seçildi.\n"
                    f"• **AG / OG Akımları:** {facts['lv_current_a']} A (0.4 kV) / {facts['mv_current_a']} A\n"
                    f"• **OG Hücre Yapısı:** {facts['mv_cells_summary'] or 'Giriş + Çıkış + Trafo Koruma'}\n"
                    f"• **Konum Kuralı:** {loc_note}"
                )
            return (
                f"Aktif projede kurulu güç **{_fmt_tr(facts['inverter_kw_ac'], 1)} kW AC** olduğu için (≤100 kW sınırı) "
                "ayrı bir OG trafo köşküne ihtiyaç duyulmadan **mevcut 0.4 kV AG ana dağıtım panosundan** bağlantı öngörülmüştür."
            )
        return (
            "SolarAgent AI, **100 kW AC üzerindeki** tüm santrallerde TEDAŞ yönetmeliğine uygun olarak `1.15 × AC Güç` formülüyle "
            "**100 kVA – 2.500 kVA** standart kademelerde (34.5 / 31.5 / 15.8 kV) Yağlı Hermetik veya Kuru Tip trafo köşkünü, OG kesici hücreleri ve AG/OG akımlarını otomatik boyutlandırır."
        )

    # 2. Amortization / ROI / Price / Discount / Cost
    if any(k in q for k in ("amortisman", "roi", "maliyet", "fiyat", "bütçe", "kaç yıl", "kazanç", "indirim", "dolar", "capex")):
        if has_p:
            per_kwp = f" (${_fmt_tr(facts['capex_per_kwp'])}/kWp ölçek birim fiyatıyla)" if facts["capex_per_kwp"] else ""
            return (
                f"Aktif **{facts['customer']}** projesinin finansal özeti:\n"
                f"• **Anahtar Teslim Yatırım:** **${_fmt_tr(facts['capex_usd'])}** (~{_fmt_tr(facts['capex_tl'])} TL){per_kwp}\n"
                f"• **Yıllık Üretim & Tasarruf:** **{_fmt_tr(facts['annual_kwh'])} kWh/yıl** → **{_fmt_tr(facts['annual_savings_tl'])} TL/yıl**\n"
                f"• **Amortisman (Geri Dönüş):** **{facts['payback_years']} Yıl** (%0.5/yıl panel yaşlanması dahil 25 yıllık ROI: **%{_fmt_tr(facts['roi_25y_pct'], 1)}**).\n"
                "Amortismanı daha da kısaltmak için `Optimum Eğimi Uygula` butonunu kullanabilir veya `620–700 Wp` N-Type panellerle konstrüksiyon birim maliyetini düşürebilirsiniz."
            )
        return (
            "SolarAgent AI, santral büyüklüğüne göre **7 kademeli ölçek birim fiyatı ($530–$760/kWp)** uygular ve 25 yıllık nakit akışında "
            "banka fizibilitelerine uygun **%0.5/yıl PV panel yaşlanma (degradation)** payını hesaba katar. Türkiye sanayi tarifelerinde amortisman genelde **2.7 – 4.1 yıl** aralığındadır."
        )

    # 3. Table Layout (2P / 1P / 2L) & Shading & Panel Wattage
    if any(k in q for k in ("2p", "1p", "2l", "dizilim", "masa", "gölge", "panel", "watt", "özel ölçü")):
        if has_p:
            return (
                f"Bu sahada **{_fmt_tr(facts['panel_count'])} adet {facts['panel_watt_p']} Wp** panel ile **{_fmt_tr(facts['system_kwp'], 2)} kWp DC** güce ulaşıldı "
                f"(Masa tipi: **{facts['table_layout']}**).\n"
                "• **Optimum (AUTO):** Poligonun şekline göre `2P Dikey`, `2L Yatay` ve `1P` dizilimleri 4 farklı satır fazında deneyip en yüksek kWp veren düzeni otomatik seçer.\n"
                "• **Kış Gölge Koruması:** 21 Aralık öğle güneş açısına göre sıra arası mesafe hesaplanır ve <4 kolonlu verimsiz köşe parçaları otomatik temizlenir."
            )
        return (
            "Stüdyoda **550W – 700W** N-Type Bifacial katalog panelleri seçebilir veya **Özel Ölçü** ile kendi Wp/mm değerlerinizi girebilirsiniz. "
            "Arazi modunda **Optimum (AUTO)** seçeneği `2P`, `1P` ve `2L` çelik masaları karşılaştırıp parsel geometrisine en çok panel sığdıran dizilimi seçer."
        )

    # 4. Roof types (Gable / Beşik / Flat / Shed) & Terrain Slope
    if any(k in q for k in ("çatı", "beşik", "üçgen", "eğim", "arazi", "dağ", "tepe", "topoğrafya", "dem")):
        if has_p and facts["is_land"] and facts["avg_slope_pct"] > 0:
            return (
                f"Bu arazi parselinde **Copernicus DEM** uydu verisine göre ortalama eğim **%{facts['avg_slope_pct']}** "
                f"({facts['aspect_label'] or 'doğal eğim'}).\n"
                "• 3D sahnede sağ üstteki **`Eğim 2.5×`** butonuyla arazi kesitini büyüterek inceleyebilirsiniz.\n"
                "• %12'ye kadar güney bakılı eğimler GES için idealdir; %15 üzeri dik yamaçlarda hafriyat veya kademeli çelik masa önerilir."
            )
        return (
            "SolarAgent AI hem **Çatı** hem **Arazi** topografyasını 3 boyutlu modeller:\n"
            "• **Çatı GES:** `Düz (Teras)`, `Beşik (Üçgen Çatı — Tek veya Çift Yüzey)` ve `Tek Eğimli (Sundurma)` modelleri desteklenir.\n"
            "• **Arazi GES:** Canlı **Copernicus DEM** uydu rakım verisiyle arazinin gerçek `%` eğimi ve bakı yönü (Güney/Kuzey) 3D sahneye aktarılır."
        )

    # 5. TKGM Parcel & Multi-Parcel (Tevhid)
    if any(k in q for k in ("tkgm", "parsel", "ada", "tapu", "tevhid", "birleştir", "yan yana", "çekme", "kablo", "yasal")):
        return (
            "Resmi **81 İl TKGM MEGSİS** entegrasyonu ile İl/İlçe/Mahalle/Ada/Parsel girerek veya uydu haritasında tarlaya tıklayarak gerçek yamuk tapu sınırını çekebilirsiniz.\n"
            "• **Çoklu Parsel (Tevhid):** Parsel kutusuna `133/2 + 134/1` veya `10+12` yazarak yan yana parselleri tek santralde birleştirebilirsiniz.\n"
            "• **Yasal Sınır Güvencesi:** 5m imar çekme mesafesi, trafo köşkü ve mavi AC yeraltı kablo kanalları matematiksel olarak **%100 parsel sınırları içinde** tutulur."
        )

    # 6. AutoCAD DXF, SLD, PDF & Exports
    if any(k in q for k in ("autocad", "dxf", "solidworks", "sld", "tek hat", "pdf", "bom", "çıktı", "indir")):
        return (
            "Hesaplama tamamlandığında sağ üst bar ve orta sekmelerden **3 resmi mühendislik çıktısı** alabilirsiniz:\n"
            "1. **`AutoCAD (.dxf)`:** `ROOF_BOUNDARY`, `USABLE_AREA`, `SOLAR_PANELS`, `TRANSFORMER_KIOSK`, `INVERTERS` ve `AC_CABLES` katmanlarıyla 1:1 metre ölçekli R2010 çizimi.\n"
            "2. **`Tek Hat (.svg)`:** IEC 60617 standardında PV dizi, invertör, AG/OG akım ve trafo kesici şeması + Malzeme Listesi (BoM).\n"
            "3. **`Teklif Raporu (.pdf)`:** Şirket logonuzun (White-Label) basılı olduğu vektörel CAD paftalı 25 yıllık müşteri teklif dosyası."
        )

    # 7. Admin Approval, Chat & Roles (CRM)
    if any(k in q for k in ("onay", "admin", "satıcı", "satış", "mühendis", "yetki", "mesaj", "crm", "rol")):
        return (
            "Kurumsal Portalda (`/admin.html`) **3 kademeli yetki ve onay mekanizması** çalışır:\n"
            "• **Satıcı & Mühendis:** Teklifi hazırlayıp **💬 Mesaj & Onay** penceresinden not yazarak **Admin Onayına Gönder** butonuna basar (satıcılar Admin'in belirlediği `%8` indirim limitini aşamaz).\n"
            "• **Admin (Yönetici):** Onay bekleyen projeleri inceler, aynı sohbet ekranından yanıt yazarak **✅ Teklifi Onayla** veya **↩ Revize İste** kararını verir; ayrıca `USD/TRY` kuru, `$/kWp` fiyatları ve şirket logosunu yönetir."
        )

    # 8. TEDAŞ / Call Letter / Regulation
    if any(k in q for k in ("tedaş", "edaş", "çağrı mektubu", "lisanssız", "mahsuplaşma", "yönetmelik")):
        return (
            "Türkiye'de Lisanssız GES (5.1.h / öz tüketim) sürecinde önce abone sözleşme gücüne göre ilgili **EDAŞ'a Çağrı Mektubu** başvurusu yapılır. "
            "Çağrı mektubu onaylandıktan sonra **TEDAŞ proje onayı** (yerleşim DXF paftası, IEC 60617 Tek Hat Şeması, trafo koruma hesapları ve statik rapor) sunulur — SolarAgent AI bu ön projelendirme paketini saniyeler içinde hazırlar."
        )

    # 9. Default smart summary (uses active project if available!)
    if has_p:
        s_type = "Arazi GES" if facts["is_land"] else "Çatı GES"
        tr_part = f", **{facts['transformer_kva']} kVA** trafo" if facts["transformer_kva"] > 0 else " (AG direkt bağlantı)"
        return (
            f"Merhaba! Şu an ekrandaki **{facts['customer']} ({facts['city']} — {s_type})** projesini inceliyorum:\n"
            f"• **Kapasite:** {_fmt_tr(facts['panel_count'])} × {facts['panel_watt_p']} Wp = **{_fmt_tr(facts['system_kwp'], 2)} kWp DC** / {_fmt_tr(facts['inverter_kw_ac'], 0)} kW AC{tr_part}\n"
            f"• **Üretim & Yatırım:** Yılda **{_fmt_tr(facts['annual_kwh'])} kWh** üretim • **${_fmt_tr(facts['capex_usd'])}** yatırım • **{facts['payback_years']} yıl** amortisman.\n"
            "Bana bu projenin **trafo seçimi, masa dizilimi (2P/2L), amortisman optimizasyonu, TKGM çoklu parsel** veya **Admin onay süreci** hakkında her şeyi sorabilirsiniz!"
        )

    return (
        "Merhaba! Ben **SolarAgent AI Mühendis & Satış Asistanı**. Size şu konularda anında yardımcı olabilirim:\n"
        "• **3D Stüdyo & TKGM:** 81 il canlı Ada/Parsel sorgusu, çoklu parsel birleştirme (`10+12`), 3D arazi eğimi ve Beşik (Üçgen) çatı tasarımı\n"
        "• **Elektrik & CAD:** Trafo köşkü (kVA), invertör (DC/AC), IEC 60617 Tek Hat Şeması ve AutoCAD `.dxf` çıktıları\n"
        "• **CRM & Onay:** Satış/Mühendis teklif hazırlama, proje içi mesajlaşma ve Admin onay süreci."
    )


def generate_assistant_reply(
    message: str,
    history: Optional[list[dict[str, str]]] = None,
    page: str = "studio",
    project_context: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    facts = _extract_context_facts(project_context)
    llm_txt = _try_llm_reply(message, facts, history or [], page)
    mode = "llm" if llm_txt else "deterministic_expert"
    reply = llm_txt or _deterministic_engineering_reply(message, facts, page)

    if facts.get("has_project"):
        suggestions = [
            "Bu projede trafo ve OG hücre seçimi nasıl yapıldı?",
            "Amortisman süresini nasıl daha da düşürebiliriz?",
            "2P ile 2L masa dizilimi farkı nedir?",
            "AutoCAD (.dxf) ve Tek Hat (.svg) neleri içeriyor?",
        ]
    elif page == "admin":
        suggestions = [
            "Proje içi mesajlaşma ve Admin onayı nasıl çalışır?",
            "Satıcı indirim limiti ve $/kWp fiyatları nereden değişir?",
            "PDF tekliflere şirket logosu nasıl eklenir?",
        ]
    else:
        suggestions = [
            "Yan yana iki TKGM parseli nasıl birleştirilir?",
            "Trafo köşkü ve kablolar parsel dışına taşar mı?",
            "TEDAŞ çağrı mektubu ve onay süreci nasıl işler?",
            "Admin onaylı B2B CRM sistemi nasıl çalışır?",
        ]

    return {
        "reply": reply,
        "mode": mode,
        "has_project_context": bool(facts.get("has_project")),
        "suggestions": suggestions,
    }
