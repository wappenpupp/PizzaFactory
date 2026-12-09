"""Magyar számla PDF-ből a fő adatok kiolvasása (szállító, dátum, nettó összeg,
számlaszám). Csak szöveges PDF-en működik (pl. számlázó programból letöltött);
szkennelt képből nem olvas. Minden mező legjobb tipp – mentés előtt ellenőrizni kell."""
import datetime
import re
from decimal import Decimal, InvalidOperation

_DATE = r"(20\d{2})[.\-/ ]\s*(\d{1,2})[.\-/ ]\s*(\d{1,2})"
_NUM = r"(-?\d{1,3}(?:[ . ]\d{3})+(?:,\d{1,2})?|-?\d+(?:,\d{1,2})?)"


def pdf_text(fileobj):
    from pypdf import PdfReader
    fileobj.seek(0)
    reader = PdfReader(fileobj)
    text = "\n".join((page.extract_text() or "") for page in reader.pages[:5])
    fileobj.seek(0)
    return text


def _num(s):
    s = s.replace(" ", " ").replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(".", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _date_after(text, labels):
    for label in labels:
        m = re.search(label + r"[^\n\d]{0,40}" + _DATE, text, re.I)
        if m:
            try:
                return datetime.date(int(m[1]), int(m[2]), int(m[3]))
            except ValueError:
                pass
    return None


def _amount_after(text, labels):
    for label in labels:
        for m in re.finditer(label + r"[^\n\d-]{0,60}" + _NUM, text, re.I):
            v = _num(m[1])
            if v is not None and v != 0:
                return v.quantize(Decimal(1))
    return None


def parse_invoice_text(text):
    data = {}
    data["date"] = _date_after(text, [r"teljes[ií]t[ée]s(?:\s+(?:d[áa]tuma|kelte|ideje))?",
                                       r"sz[áa]mla\s+kelte", r"ki[áa]ll[ií]t[áa]s(?:\s+d[áa]tuma)?", r"kelt"])
    if not data["date"]:
        m = re.search(_DATE, text)
        if m:
            try:
                data["date"] = datetime.date(int(m[1]), int(m[2]), int(m[3]))
            except ValueError:
                pass
    data["net"] = _amount_after(text, [r"nett[óo]\s+(?:[ée]rt[ée]k\s+)?(?:[öo]sszesen|[öo]sszeg)",
                                       r"[öo]sszesen\s+nett[óo]", r"nett[óo]"])
    data["gross"] = _amount_after(text, [r"fizetend[őo]\s+[öo]sszeg", r"fizetend[őo]",
                                         r"brutt[óo]\s+(?:[ée]rt[ée]k\s+)?(?:[öo]sszesen|[öo]sszeg)", r"brutt[óo]"])
    m = re.search(r"(?:sz[áa]mlasz[áa]m|sz[áa]mla\s+sorsz[áa]ma|sorsz[áa]m)\s*[:.]?\s*([A-Z0-9][A-Z0-9/\-_.]{2,})", text, re.I)
    data["number"] = m[1] if m else ""
    data["supplier"] = ""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for i, line in enumerate(lines):
        m = re.match(r"(?:elad[óo]|sz[áa]ll[ií]t[óo]|kibocs[áa]t[óo]|sz[áa]mlakibocs[áa]t[óo])\s*(?:neve|adatai)?\s*[:]?\s*(.*)", line, re.I)
        if m:
            name = m[1].strip(" :")
            if not name and i + 1 < len(lines):
                name = lines[i + 1]
            if name and not re.match(r"(?:vev[őo]|n[ée]v)\b", name, re.I):
                data["supplier"] = name[:100]
                break
    if not data["supplier"]:
        m = re.search(r"([A-ZÁÉÍÓÖŐÚÜŰ][^\n]{1,80}?\b(?:Kft|Zrt|Nyrt|Bt|Kkt)\.?)", text)
        data["supplier"] = m[1].strip() if m else ""
    return data
