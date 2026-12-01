"""Checks a business against public government registers, free and without keys:

- Romania: ANAF public web service (company name, address, VAT status) by CUI.
- EU: the European Commission's VIES service (valid VAT number, registered name and address).
Other countries: the numbers are shown as the owner entered them, marked "not checked", until a free register is connected."""
import json
import re
import urllib.request
from datetime import date, datetime, timezone

EU = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "GR", "ES", "FI", "FR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"}
ANAF = "https://webservicesp.anaf.ro/api/PlatitorTvaRest/v9/tva"
VIES = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{num}"


def _get(url, data=None, timeout=12):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Econarca business check (support@econarca.com)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def anaf(cui):
    digits = re.sub(r"\D", "", cui or "")
    if not digits:
        return None
    r = _get(ANAF, [{"cui": int(digits), "data": date.today().isoformat()}])
    found = (r.get("found") or [])
    if not found:
        return {"ok": False, "source": "ANAF", "note": "No company with this CUI in the ANAF register."}
    g = found[0].get("date_generale") or {}
    vat = (found[0].get("inregistrare_scop_Tva") or {}).get("scpTVA")
    inactive = (found[0].get("stare_inactiv") or {}).get("statusInactivi")
    return {"ok": not inactive, "source": "ANAF", "name": g.get("denumire", ""), "address": g.get("adresa", ""), "vat": bool(vat),
            "note": "Inactive taxpayer in the ANAF register." if inactive else ""}


def vies(cc, vat):
    cc = "EL" if cc == "GR" else cc
    num = re.sub(r"[^0-9A-Za-z]", "", vat or "").upper()
    if num.startswith(cc):
        num = num[len(cc):]
    if not num:
        return None
    r = _get(VIES.format(cc=cc, num=num))
    if r.get("userError") and r.get("userError") not in ("VALID", "INVALID"):
        return {"ok": False, "source": "VIES", "note": "The VAT register of this country is not answering now. Try again later."}
    return {"ok": bool(r.get("isValid")), "source": "VIES", "name": (r.get("name") or "").strip("- "), "address": (r.get("address") or "").strip("- "),
            "vat": bool(r.get("isValid")), "note": "" if r.get("isValid") else "This VAT number is not valid in VIES."}


def check(country, company_no, vat_no):
    """The best answer the free registers give, or a plain note saying why nothing could be checked."""
    try:
        if country == "RO" and (company_no or vat_no):
            res = anaf(company_no or vat_no)
            if res:
                return res
        if country in EU and vat_no:
            res = vies(country, vat_no)
            if res:
                return res
    except Exception:
        return {"ok": False, "source": "", "note": "The register could not be reached. Try again later."}
    return {"ok": False, "source": "", "note": "No free public register is connected for this country yet. The numbers are shown as you entered them."}


def save(c, shop_id, owner_id, country, legal_name, company_no, vat_no):
    s = c.execute("SELECT id, verified_at FROM shops WHERE id=%s AND owner_id=%s", (shop_id, owner_id)).fetchone()
    if not s:
        raise ValueError("Set up your business page first.")
    legal_name, company_no, vat_no = (legal_name or "").strip()[:200], (company_no or "").strip()[:40], (vat_no or "").strip()[:40]
    if not (company_no or vat_no):
        raise ValueError("Enter the company number or the VAT number.")
    res = check(country, company_no, vat_no)
    c.execute("UPDATE shops SET legal_name=%s, company_no=%s, vat_no=%s, verified_at=%s, verified_source=%s, verified_name=%s, verified_address=%s, verify_note=%s "
              "WHERE id=%s", (legal_name or res.get("name", ""), company_no, vat_no, datetime.now(timezone.utc) if res["ok"] else None, res.get("source", ""),
                              res.get("name", ""), res.get("address", "")[:300], res.get("note", ""), shop_id))
    return res