"""Electricity bill parser using Vision LLM, deterministic PDF text reader, and fallback."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from agents.state import BillData

load_dotenv()

_EXTRACTION_PROMPT = (
    "You are an expert Turkish industrial electricity bill reader. "
    "Extract the subscriber/company name, city, monthly consumption in kWh, "
    "annual consumption in kWh (if not shown, multiply monthly by 12), "
    "effective unit price in TL/kWh (total bill amount divided by kWh if not explicitly printed), "
    "tariff type, and billing period (YYYY-MM). "
    "Return ONLY valid JSON matching the requested schema."
)


class _ExtractedBillFields(BaseModel):
    subscriber_name: str = Field(..., description="Customer or company name")
    city: str = Field(..., description="City or province")
    monthly_consumption_kwh: float = Field(..., gt=0)
    annual_consumption_kwh: float = Field(..., gt=0)
    unit_price_tl: float = Field(..., gt=0)
    tariff_type: str = Field(default="Sanayi / Ticarethane")
    billing_period: str = Field(default="2026-10")


def get_demo_bill(file_path: Optional[str] = None) -> BillData:
    """Return realistic fallback bill data when no API key or file is available."""
    name_hint = Path(file_path).stem.lower() if file_path else ""
    if "izmir" in name_hint:
        return BillData(
            subscriber_name="Ege Lojistik Depolama A.Ş.",
            city="İzmir",
            monthly_consumption_kwh=18500.0,
            annual_consumption_kwh=222000.0,
            unit_price_tl=4.35,
            tariff_type="Ticarethane OG",
            billing_period="2026-10",
            source="demo_fallback",
        )
    if "ankara" in name_hint:
        return BillData(
            subscriber_name="Başkent Makina İmalat Ltd. Şti.",
            city="Ankara",
            monthly_consumption_kwh=14000.0,
            annual_consumption_kwh=168000.0,
            unit_price_tl=4.15,
            tariff_type="Sanayi AG",
            billing_period="2026-10",
            source="demo_fallback",
        )
    return BillData(
        subscriber_name="Anadolu Tekstil San. Tic. A.Ş.",
        city="Konya",
        monthly_consumption_kwh=22000.0,
        annual_consumption_kwh=264000.0,
        unit_price_tl=4.20,
        tariff_type="Sanayi OG",
        billing_period="2026-10",
        source="demo_fallback",
    )


def _guess_mime_type(file_path: Path) -> str:
    mime_type, _ = mimetypes.guess_type(str(file_path))
    if mime_type:
        return mime_type
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return "application/pdf"
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    return "image/png"


def _parse_tr_number(raw: str) -> Optional[float]:
    s = raw.strip()
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _parse_pdf_text_deterministic(file_path: Path) -> Optional[BillData]:
    """Extract Turkish e-Fatura electricity consumption & amount directly from PDF text."""
    try:
        import pymupdf

        doc = pymupdf.open(str(file_path))
        text = "\n".join(page.get_text("text") for page in doc)
        if len(text.strip()) < 30:
            return None

        kwh_val: Optional[float] = None
        for m in re.finditer(r"([\d\.,]+)\s*kWh", text, flags=re.IGNORECASE):
            v = _parse_tr_number(m.group(1))
            if v and 50.0 <= v <= 5_000_000.0:
                kwh_val = v
                break

        total_tl: Optional[float] = None
        for pat in [
            r"(?:Ödenecek\s*Tutar|Fatura\s*Tutarı|Toplam\s*Tutar)\s*[:\-]?\s*([\d\.,]+)\s*(?:TL|TRY|₺)?",
            r"([\d\.,]+)\s*(?:TL|TRY|₺)",
        ]:
            for m in re.finditer(pat, text, flags=re.IGNORECASE):
                v = _parse_tr_number(m.group(1))
                if v and v >= 200.0:
                    total_tl = v
                    break
            if total_tl:
                break

        if not kwh_val:
            return None

        unit_price = round(total_tl / kwh_val, 2) if (total_tl and total_tl > kwh_val * 0.5) else 4.20
        unit_price = max(1.20, min(12.00, unit_price))

        sub_match = re.search(r"(?:Sayın|Abone(?:\s*Ünvanı)?|Müşteri)\s*[:\-]\s*([^\n]{4,60})", text, re.IGNORECASE)
        subscriber = sub_match.group(1).strip() if sub_match else file_path.stem.replace("_", " ").title()

        city_match = re.search(r"(?:İl(?:/İlçe)?|Şehir)\s*[:\-]\s*([A-Za-zÇĞİÖŞÜçğıöşü]+)", text)
        city = city_match.group(1).strip() if city_match else "Türkiye"

        return BillData(
            subscriber_name=subscriber,
            city=city,
            monthly_consumption_kwh=round(kwh_val, 2),
            annual_consumption_kwh=round(kwh_val * 12.0, 2),
            unit_price_tl=unit_price,
            tariff_type="e-Fatura PDF",
            billing_period="2026-10",
            source="demo_fallback",
        )
    except Exception:
        return None


def _parse_with_gemini(file_path: Path, api_key: str) -> BillData:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    file_bytes = file_path.read_bytes()
    mime_type = _guess_mime_type(file_path)

    response = client.models.generate_content(
        model=model_name,
        contents=[
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
            _EXTRACTION_PROMPT,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_ExtractedBillFields,
            temperature=0.0,
        ),
    )
    parsed = _ExtractedBillFields.model_validate_json(response.text)
    return BillData(**parsed.model_dump(), source="gemini_vision")


def _parse_with_openai(file_path: Path, api_key: str) -> BillData:
    from openai import OpenAI

    mime_type = _guess_mime_type(file_path)
    img_bytes = file_path.read_bytes()
    if mime_type == "application/pdf":
        import pymupdf

        doc = pymupdf.open(stream=img_bytes, filetype="pdf")
        pix = doc[0].get_pixmap(dpi=150)
        img_bytes = pix.tobytes("png")
        mime_type = "image/png"

    client = OpenAI(api_key=api_key)
    model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    b64_data = base64.b64encode(img_bytes).decode("ascii")

    response = client.chat.completions.create(
        model=model_name,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"{_EXTRACTION_PROMPT}\n"
                            "Keys: subscriber_name, city, monthly_consumption_kwh, "
                            "annual_consumption_kwh, unit_price_tl, tariff_type, billing_period."
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64_data}"},
                    },
                ],
            }
        ],
    )
    raw_json = response.choices[0].message.content or "{}"
    parsed = _ExtractedBillFields.model_validate(json.loads(raw_json))
    return BillData(**parsed.model_dump(), source="openai_vision")


def parse_bill(file_path: Optional[str] = None) -> BillData:
    """Extract structured electricity bill data from an image/PDF or return fallback."""
    if not file_path:
        return get_demo_bill(None)

    path = Path(file_path)
    if not path.is_file():
        return get_demo_bill(file_path)

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            return _parse_with_gemini(path, gemini_key)
        except Exception:
            pass

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        try:
            return _parse_with_openai(path, openai_key)
        except Exception:
            pass

    if path.suffix.lower() == ".pdf":
        pdf_bill = _parse_pdf_text_deterministic(path)
        if pdf_bill is not None:
            return pdf_bill

    return get_demo_bill(file_path)
