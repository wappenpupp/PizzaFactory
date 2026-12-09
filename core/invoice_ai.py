"""Számla kiolvasása Claude-dal (szkennelt / fotózott számlához is).
Csak akkor fut, ha a szerveren be van állítva az ANTHROPIC_API_KEY (~/.pf.env).
A számla tartalma ilyenkor az Anthropic API-hoz kerül feldolgozásra."""
import base64
import datetime
import json
import os
from decimal import Decimal, InvalidOperation

MODEL = "claude-opus-5-5"
MEDIA_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}

SCHEMA = {
    "type": "object",
    "properties": {
        "supplier": {"type": "string", "description": "a számlakibocsátó (eladó) neve; nem a vevő"},
        "invoice_number": {"type": "string"},
        "fulfilment_date": {"type": "string", "description": "teljesítés dátuma ÉÉÉÉ-HH-NN, ha nincs, a kiállítás dátuma; üres, ha nem olvasható"},
        "net_total": {"type": "number", "description": "nettó végösszeg forintban; 0, ha nem olvasható"},
        "gross_total": {"type": "number", "description": "bruttó / fizetendő végösszeg forintban; 0, ha nem olvasható"},
        "description": {"type": "string", "description": "a számlán szereplő tétel(ek) rövid magyar megnevezése, max 60 karakter"},
    },
    "required": ["supplier", "invoice_number", "fulfilment_date", "net_total", "gross_total", "description"],
    "additionalProperties": False,
}

PROMPT = ("Ez egy magyar számla. Olvasd ki belőle a kért adatokat. A szállító a számlát kiállító fél, "
          "a vevő (Pizza-Lab Kft. vagy Tenke Gergő Kft. / Sebaj) nem szállító. Ha egy adat nem olvasható, "
          "hagyd üresen (számnál 0). Ne találj ki adatot.")


def available():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def media_type(filename):
    return MEDIA_TYPES.get(os.path.splitext(filename.lower())[1])


def read_invoice(upload):
    """Visszaad: dict a invoice_parse.parse_invoice_text-tel azonos kulcsokkal, + description."""
    import anthropic

    mtype = media_type(upload.name)
    if not mtype:
        return {}
    upload.seek(0)
    data = base64.standard_b64encode(upload.read()).decode("ascii")
    upload.seek(0)
    block = ({"type": "document", "source": {"type": "base64", "media_type": mtype, "data": data}}
             if mtype == "application/pdf" else
             {"type": "image", "source": {"type": "base64", "media_type": mtype, "data": data}})
    client = anthropic.Anthropic(timeout=90, max_retries=1)
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": [block, {"type": "text", "text": PROMPT}]}],
    )
    if response.stop_reason == "refusal":
        return {}
    text = next((b.text for b in response.content if b.type == "text"), "")
    raw = json.loads(text) if text else {}
    out = {"supplier": (raw.get("supplier") or "").strip(), "number": (raw.get("invoice_number") or "").strip(),
           "description": (raw.get("description") or "").strip(), "date": None, "net": None, "gross": None}
    try:
        out["date"] = datetime.date.fromisoformat(raw.get("fulfilment_date") or "")
    except ValueError:
        pass
    for key, src in (("net", "net_total"), ("gross", "gross_total")):
        try:
            v = Decimal(str(raw.get(src) or 0)).quantize(Decimal(1))
            out[key] = v if v > 0 else None
        except InvalidOperation:
            pass
    return out
