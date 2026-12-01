"""World data: every country on the planet, which ones are open for play, their cities, professions and the map projection."""
import json, math
from pathlib import Path

CONTINENTS = {"na": "North America", "ca": "Central America and the Caribbean", "sa": "South America", "eu": "Europe", "af": "Africa", "as": "Asia", "oc": "Oceania"}
ARC = ["af", "na", "ca", "eu", "sa", "as", "oc"]          # left-to-right order on the arc; the open continents sit in the middle
EU = "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split()
EUROPE_MORE = "AD AL BA BY CH IS LI MC MD ME MK NO RS RU SM UA VA XK".split()      # the rest of Europe, opened 29 Nov 2026
FIRST_OPEN = set(EU) | set(EUROPE_MORE) | {"GB", "US", "CA"} | set("AR BO BR CL CO EC GY PY PE SR UY VE".split())
EXTRA = {"XK", "PS", "TW", "HK", "MO", "PR", "GL", "FO", "GI"} | set("AW CW SX BQ KY BM VG VI TC AI MS GP MQ GF BL MF PM FK RE YT SH EH NC PF GU AS MP CK NU TK WF GG JE IM AX".split())      # places the country list does not mark as independent but people live in and expect
LANG3 = {"ron": "ro", "deu": "de", "fra": "fr", "ita": "it", "spa": "es", "por": "pt", "rus": "ru", "ukr": "uk", "pol": "pl", "eng": "en",
         "hin": "hi", "ben": "bn", "urd": "ur", "ara": "ar", "fas": "fa", "heb": "he", "tur": "tr", "zho": "zh", "jpn": "ja", "kor": "ko",
         "ind": "id", "msa": "ms", "zsm": "ms", "vie": "vi", "tha": "th", "fil": "tl", "swa": "sw", "amh": "am", "hau": "ha", "yor": "yo",
         "nld": "nl", "ell": "el", "hun": "hu", "ces": "cs", "slk": "sk", "slv": "sl", "hrv": "hr", "srp": "sr", "bos": "bs", "bul": "bg",
         "mkd": "mk", "sqi": "sq", "swe": "sv", "dan": "da", "nor": "no", "nob": "no", "nno": "no", "fin": "fi", "est": "et", "lav": "lv",
         "lit": "lt", "isl": "is", "gle": "ga", "mlt": "mt", "kat": "ka", "hye": "hy", "aze": "az", "kaz": "kk", "uzb": "uz", "kir": "ky",
         "tgk": "tg", "tuk": "tk", "mon": "mn", "nep": "ne", "sin": "si", "tam": "ta", "mya": "my", "khm": "km", "lao": "lo", "pus": "ps",
         "som": "so", "mlg": "mg", "kin": "rw", "zul": "zu", "afr": "af", "bel": "be", "div": "dv", "dzo": "dz", "tir": "ti", "cat": "ca"}
LANG_FIX = {"IN": "hi", "PK": "ur", "BD": "bn", "CA": "en", "BE": "fr", "LU": "fr", "CH": "de", "MT": "en", "IE": "en", "CY": "en", "PY": "es", "BO": "es", "PE": "es", "IL": "he", "UZ": "uz", "KZ": "kk", "KG": "ky", "TJ": "tg", "TM": "tk", "BY": "be", "AT": "de", "TZ": "sw", "NA": "en",
            "SO": "so", "ER": "ti", "MG": "mg", "RW": "rw", "MY": "ms", "PH": "tl", "MO": "zh"}


def fix_lang(code, lang):
    """The country's main language, from LANG_FIX once the site offers it; until then the language chosen from the country's data."""
    from .i18n import LANGS
    fix = LANG_FIX.get(code)
    return fix if fix and fix in LANGS else lang
LANG_HOME = {"ro": "RO", "de": "DE", "fr": "FR", "it": "IT", "es": "ES", "pt": "PT", "ru": "RU", "uk": "UA", "pl": "PL"}
# continent: (centre lat, centre lon, lon min, lon max, lat min, lat max) - Lambert azimuthal equal-area, one view per continent
VIEW = {"eu": (53, 12, -25, 45, 34, 72), "na": (48, -100, -170, -50, 14, 84), "ca": (16, -77, -93, -58, 6, 28), "sa": (-22, -60, -83, -33, -56, 13),
        "af": (2, 18, -20, 55, -36, 38), "as": (35, 90, 25, 150, -11, 78), "oc": (-22, 150, 110, 180, -48, 5)}
CITIES = {
    "AT": [("Vienna", 48.21, 16.37), ("Graz", 47.07, 15.44), ("Salzburg", 47.80, 13.04)],
    "BE": [("Brussels", 50.85, 4.35), ("Antwerp", 51.22, 4.40), ("Ghent", 51.05, 3.72)],
    "BG": [("Sofia", 42.70, 23.32), ("Plovdiv", 42.14, 24.75), ("Varna", 43.21, 27.91)],
    "HR": [("Zagreb", 45.81, 15.98), ("Split", 43.51, 16.44)],
    "CY": [("Nicosia", 35.17, 33.36), ("Limassol", 34.68, 33.04)],
    "CZ": [("Prague", 50.08, 14.44), ("Brno", 49.20, 16.61)],
    "DK": [("Copenhagen", 55.68, 12.57), ("Aarhus", 56.16, 10.20)],
    "EE": [("Tallinn", 59.44, 24.75), ("Tartu", 58.38, 26.72)],
    "FI": [("Helsinki", 60.17, 24.94), ("Tampere", 61.50, 23.76), ("Oulu", 65.01, 25.47)],
    "FR": [("Paris", 48.86, 2.35), ("Lyon", 45.76, 4.84), ("Marseille", 43.30, 5.37), ("Toulouse", 43.60, 1.44)],
    "DE": [("Berlin", 52.52, 13.40), ("Hamburg", 53.55, 9.99), ("Munich", 48.14, 11.58), ("Cologne", 50.94, 6.96)],
    "GR": [("Athens", 37.98, 23.73), ("Thessaloniki", 40.64, 22.94)],
    "HU": [("Budapest", 47.50, 19.04), ("Debrecen", 47.53, 21.63)],
    "IE": [("Dublin", 53.35, -6.26), ("Cork", 51.90, -8.47)],
    "IT": [("Rome", 41.90, 12.50), ("Milan", 45.46, 9.19), ("Naples", 40.85, 14.27), ("Turin", 45.07, 7.69)],
    "LV": [("Riga", 56.95, 24.11)], "LT": [("Vilnius", 54.69, 25.28), ("Kaunas", 54.90, 23.90)],
    "LU": [("Luxembourg", 49.61, 6.13)], "MT": [("Valletta", 35.90, 14.51)],
    "NL": [("Amsterdam", 52.37, 4.90), ("Rotterdam", 51.92, 4.48)],
    "PL": [("Warsaw", 52.23, 21.01), ("Krak\u00f3w", 50.06, 19.94), ("Gda\u0144sk", 54.35, 18.65), ("Wroc\u0142aw", 51.11, 17.03)],
    "PT": [("Lisbon", 38.72, -9.14), ("Porto", 41.15, -8.61)],
    "RO": [("Bucharest", 44.43, 26.10), ("Cluj-Napoca", 46.77, 23.60), ("Ia\u0219i", 47.16, 27.59), ("Timi\u0219oara", 45.76, 21.23)],
    "SK": [("Bratislava", 48.15, 17.11), ("Ko\u0161ice", 48.72, 21.26)], "SI": [("Ljubljana", 46.06, 14.51)],
    "ES": [("Madrid", 40.42, -3.70), ("Barcelona", 41.39, 2.17), ("Valencia", 39.47, -0.38), ("Seville", 37.39, -5.98)],
    "SE": [("Stockholm", 59.33, 18.07), ("Gothenburg", 57.71, 11.97), ("Malm\u00f6", 55.60, 13.00)],
    "NO": [("Oslo", 59.91, 10.75), ("Bergen", 60.39, 5.32), ("Trondheim", 63.43, 10.40)],
    "CH": [("Bern", 46.95, 7.45), ("Zurich", 47.37, 8.54), ("Geneva", 46.20, 6.14)], "IS": [("Reykjavik", 64.15, -21.94)],
    "UA": [("Kyiv", 50.45, 30.52), ("Lviv", 49.84, 24.03), ("Odesa", 46.48, 30.73), ("Kharkiv", 49.99, 36.23)],
    "MD": [("Chi\u0219in\u0103u", 47.01, 28.86), ("B\u0103l\u021bi", 47.76, 27.93)], "RS": [("Belgrade", 44.79, 20.45), ("Novi Sad", 45.27, 19.83)],
    "BA": [("Sarajevo", 43.86, 18.41), ("Banja Luka", 44.77, 17.19)], "ME": [("Podgorica", 42.44, 19.26)], "MK": [("Skopje", 42.00, 21.43)],
    "AL": [("Tirana", 41.33, 19.82)], "XK": [("Pristina", 42.66, 21.17)], "BY": [("Minsk", 53.90, 27.57)],
    "RU": [("Moscow", 55.76, 37.62), ("Saint Petersburg", 59.93, 30.34), ("Kazan", 55.79, 49.12)],
    "AD": [("Andorra la Vella", 42.51, 1.52)], "MC": [("Monaco", 43.74, 7.42)], "SM": [("San Marino", 43.94, 12.45)],
    "VA": [("Vatican City", 41.90, 12.45)], "LI": [("Vaduz", 47.14, 9.52)],
    "GB": [("London", 51.51, -0.13), ("Manchester", 53.48, -2.24), ("Edinburgh", 55.95, -3.19), ("Cardiff", 51.48, -3.18), ("Belfast", 54.60, -5.93)],
    "US": [("Washington", 38.91, -77.04), ("New York", 40.71, -74.01), ("Chicago", 41.88, -87.63), ("Houston", 29.76, -95.37),
           ("Los Angeles", 34.05, -118.24), ("Seattle", 47.61, -122.33), ("Miami", 25.76, -80.19), ("Denver", 39.74, -104.99)],
    "CA": [("Ottawa", 45.42, -75.70), ("Toronto", 43.65, -79.38), ("Montreal", 45.50, -73.57), ("Vancouver", 49.28, -123.12), ("Calgary", 51.05, -114.07)],
    "AR": [("Buenos Aires", -34.60, -58.38), ("C\u00f3rdoba", -31.42, -64.18), ("Mendoza", -32.89, -68.84)],
    "BO": [("La Paz", -16.50, -68.15), ("Santa Cruz", -17.78, -63.18)],
    "BR": [("Bras\u00edlia", -15.79, -47.88), ("S\u00e3o Paulo", -23.55, -46.63), ("Rio de Janeiro", -22.91, -43.17), ("Salvador", -12.97, -38.50), ("Manaus", -3.12, -60.02)],
    "CL": [("Santiago", -33.45, -70.67), ("Valpara\u00edso", -33.05, -71.62), ("Concepci\u00f3n", -36.83, -73.05)],
    "CO": [("Bogot\u00e1", 4.71, -74.07), ("Medell\u00edn", 6.24, -75.58), ("Cali", 3.45, -76.53)],
    "EC": [("Quito", -0.18, -78.47), ("Guayaquil", -2.19, -79.89)], "GY": [("Georgetown", 6.80, -58.16)],
    "PY": [("Asunci\u00f3n", -25.26, -57.58)], "PE": [("Lima", -12.05, -77.04), ("Cusco", -13.53, -71.97), ("Arequipa", -16.41, -71.54)],
    "SR": [("Paramaribo", 5.85, -55.20)], "UY": [("Montevideo", -34.90, -56.16)], "VE": [("Caracas", 10.48, -66.90), ("Maracaibo", 10.65, -71.61)],
}
# profession key: (label, engraving shown on the citizen's passport)
PROFESSIONS = {
    "citizen": ("Citizen", "registry"), "farmer": ("Farmer or grower", "farm"), "builder": ("Builder", "site"),
    "trades": ("Electrician, plumber or installer", "trades"), "craft": ("Craftsperson or maker", "workshop"),
    "remote": ("Designer, programmer or online professional", "studio"), "shop": ("Shopkeeper", "street"),
    "food": ("Baker, cook or restaurant owner", "foodmarket"), "courier": ("Courier or driver", "depot"),
    "trader": ("Importer or exporter", "port"), "seller": ("Second-hand seller", "flea"),
}
from . import trades as _trades          # every trade is also a profession a citizen can choose; old keys stay valid
PROFESSIONS.update({k: (v[0], _trades.FIELD[v[1]][1]) for k, v in _trades.TRADE.items()})
MARKET_IMG = {"remote": "studio", "onsite": "site", "shop": "street", "personal": "flea", "local": "foodmarket", "property": "site", "vehicles": "depot"}
DATA = Path(__file__).parent / "data" / "world.json"
_world = None


def project(lat0, lon0, lat, lon):
    """Lambert azimuthal equal-area on the unit sphere."""
    p0, p, dl = math.radians(lat0), math.radians(lat), math.radians(lon - lon0)
    cosc = math.sin(p0) * math.sin(p) + math.cos(p0) * math.cos(p) * math.cos(dl)
    k = math.sqrt(2 / max(1 + cosc, 0.05))
    return k * math.cos(p) * math.sin(dl), k * (math.cos(p0) * math.sin(p) - math.sin(p0) * math.cos(p) * math.cos(dl))


def continent_of(r):
    reg, sub = r.get("region"), r.get("subregion", "")
    if reg == "Americas":
        if sub in ("Central America", "Caribbean") and r.get("cca2") != "MX":      # Mexico stays with North America, where people look for it
            return "ca"
        return "sa" if sub == "South America" else "na"
    return {"Europe": "eu", "Africa": "af", "Asia": "as", "Oceania": "oc"}.get(reg)


def load():
    """Countries and maps built by buildworld.py. Without the file (first run, tests) a small built-in list keeps the app working."""
    global _world
    if _world is None:
        if DATA.exists():
            _world = json.loads(DATA.read_text(encoding="utf-8"))
        else:
            names = {"RO": ("Romania", "eu", "ro", "Bucharest"), "DE": ("Germany", "eu", "de", "Berlin"), "US": ("United States", "na", "en", "Washington"),
                     "BR": ("Brazil", "sa", "pt", "Brasilia"), "JP": ("Japan", "as", "en", "Tokyo")}
            _world = {"countries": {k: {"name": n, "native": n, "cont": c, "lang": l, "capital": cap} for k, (n, c, l, cap) in names.items()}, "maps": {}}
    return _world


_names = None


def cname(code, lang, default=""):
    """A country's name in the reader's language (Unicode CLDR names, generated by babel into data/country_names.json)."""
    global _names
    if _names is None:
        try:
            _names = json.loads((Path(__file__).parent / "data" / "country_names.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _names = {}
    name = (_names.get(lang) or {}).get(code) or default
    if lang == "en":
        name = EN_PLAIN.get(code) or name.replace(" & ", " and ").replace("St. ", "Saint ")
    return name


EN_PLAIN = {"CD": "DR Congo", "CG": "Republic of the Congo", "MM": "Myanmar", "HK": "Hong Kong", "MO": "Macao", "PS": "Palestine",
            "VC": "Saint Vincent and the Grenadines", "UM": "US Outlying Islands", "VI": "US Virgin Islands"}


def name_key(name):
    """Sort key for country names: accents and case ignored, so Åland sits with A and Côte d'Ivoire with C."""
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", name) if not unicodedata.combining(ch)).casefold()


_places = None


def place(name, lang, code=""):
    """A capital or main city in the reader's language (Wikidata labels in data/place_names.json); other places as written."""
    global _places
    if not name or lang == "en":
        return name
    if _places is None:
        try:
            raw = json.loads((Path(__file__).parent / "data" / "place_names.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        _places = {}
        for key, labels in raw.items():
            n, _, cc = key.partition("|")
            _places[(n, cc)] = labels
            _places.setdefault((n, ""), labels)
    labels = _places.get((name, code)) or _places.get((name, ""))
    return (labels or {}).get(lang) or name
