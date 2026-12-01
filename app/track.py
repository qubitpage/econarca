"""Recognise a tracking number: which carrier it most likely belongs to, and a link where anyone can follow it.
Live status from a tracking provider (Ship24 or similar) can be added with an API key; recognition below needs no account."""
import re

POSTS = {"RO": "Poșta Română", "DE": "Deutsche Post", "GB": "Royal Mail", "US": "USPS", "FR": "La Poste", "IT": "Poste Italiane", "ES": "Correos",
         "PT": "CTT", "NL": "PostNL", "PL": "Poczta Polska", "AT": "Österreichische Post", "CH": "Swiss Post", "BE": "bpost", "SE": "PostNord",
         "DK": "PostNord", "NO": "Posten", "FI": "Posti", "IE": "An Post", "GR": "ELTA", "HU": "Magyar Posta", "CZ": "Česká pošta", "BG": "Bulgarian Posts",
         "CA": "Canada Post", "BR": "Correios", "AR": "Correo Argentino", "UA": "Ukrposhta", "MD": "Poșta Moldovei", "CN": "China Post", "JP": "Japan Post"}


def s10_valid(n):
    """Universal Postal Union S10 check digit (the ninth digit of the serial)."""
    d = [int(x) for x in n[2:10]]
    c = 11 - sum(a * b for a, b in zip(d, (8, 6, 4, 2, 3, 5, 9, 7))) % 11
    return int(n[10]) == (0 if c == 10 else 5 if c == 11 else c)


def recognise(number):
    """Returns (carrier name or '', certain?, public tracking link or '')."""
    n = re.sub(r"[\s-]", "", (number or "").upper())
    if not re.fullmatch(r"[A-Z0-9]{8,34}", n):
        return "", False, ""
    link = f"https://t.17track.net/en#nums={n}"
    if re.fullmatch(r"1Z[0-9A-Z]{16}", n):
        return "UPS", True, f"https://www.ups.com/track?tracknum={n}"
    if re.fullmatch(r"[A-Z]{2}\d{9}[A-Z]{2}", n) and s10_valid(n):
        return POSTS.get(n[-2:], f"Post ({n[-2:]})"), True, link
    if re.fullmatch(r"TBA\d{12}", n):
        return "Amazon Logistics", True, link
    if re.fullmatch(r"(94|93|92|95)\d{20}", n):
        return "USPS", True, f"https://tools.usps.com/go/TrackConfirmAction?tLabels={n}"
    if re.fullmatch(r"JJD\d{15,18}|JVGL\d{14,20}|(GM|LX|RX)[A-Z0-9]{10,20}", n):
        return "DHL", True, f"https://www.dhl.com/en/express/tracking.html?AWB={n}"
    for pattern, name in ((r"\d{10}", "DHL Express"), (r"\d{11}", "GLS"), (r"\d{12}", "FedEx"), (r"\d{14}", "DPD"), (r"\d{15}", "FedEx"), (r"\d{18}", "UPS")):
        if re.fullmatch(pattern, n):
            return name, False, link          # digits alone are shared by several carriers: a likely guess, not a certainty
    return "", False, link