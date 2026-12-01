"""Exchange rates: what 1 USDC is worth in each real currency, for showing prices in a visitor's own money.
USDC is a dollar stablecoin (1 USDC is redeemable for 1 US dollar), so USD rates are used.
Rates come once a day from ExchangeRate-API's open endpoint (attribution required: https://www.exchangerate-api.com)."""
import json, time, urllib.request

from . import core

SOURCE = "https://open.er-api.com/v6/latest/USD"
BACKUP = "https://api.frankfurter.dev/v1/latest?from=USD"      # European Central Bank reference rates (about 30 currencies), no key
CREDIT = ("Rates By Exchange Rate API", "https://www.exchangerate-api.com")
_mem = {"at": 0.0, "d": None}

_MAP = """AD:EUR AE:AED AF:AFN AG:XCD AI:XCD AL:ALL AM:AMD AO:AOA AR:ARS AS:USD AT:EUR AU:AUD AW:AWG AX:EUR AZ:AZN BA:BAM BB:BBD BD:BDT BE:EUR BF:XOF
BG:EUR BH:BHD BI:BIF BJ:XOF BL:EUR BM:BMD BN:BND BO:BOB BQ:USD BR:BRL BS:BSD BT:BTN BW:BWP BY:BYN BZ:BZD CA:CAD CC:AUD CD:CDF CF:XAF CG:XAF CH:CHF
CI:XOF CK:NZD CL:CLP CM:XAF CN:CNY CO:COP CR:CRC CU:CUP CV:CVE CW:ANG CX:AUD CY:EUR CZ:CZK DE:EUR DJ:DJF DK:DKK DM:XCD DO:DOP DZ:DZD EC:USD EE:EUR
EG:EGP EH:MAD ER:ERN ES:EUR ET:ETB FI:EUR FJ:FJD FK:FKP FM:USD FO:DKK FR:EUR GA:XAF GB:GBP GD:XCD GE:GEL GF:EUR GG:GBP GH:GHS GI:GIP GL:DKK GM:GMD
GN:GNF GP:EUR GQ:XAF GR:EUR GT:GTQ GU:USD GW:XOF GY:GYD HK:HKD HN:HNL HR:EUR HT:HTG HU:HUF ID:IDR IE:EUR IL:ILS IM:GBP IN:INR IO:USD IQ:IQD IR:IRR
IS:ISK IT:EUR JE:GBP JM:JMD JO:JOD JP:JPY KE:KES KG:KGS KH:KHR KI:AUD KM:KMF KN:XCD KP:KPW KR:KRW KW:KWD KY:KYD KZ:KZT LA:LAK LB:LBP LC:XCD LI:CHF
LK:LKR LR:LRD LS:LSL LT:EUR LU:EUR LV:EUR LY:LYD MA:MAD MC:EUR MD:MDL ME:EUR MF:EUR MG:MGA MH:USD MK:MKD ML:XOF MM:MMK MN:MNT MO:MOP MP:USD MQ:EUR
MR:MRU MS:XCD MT:EUR MU:MUR MV:MVR MW:MWK MX:MXN MY:MYR MZ:MZN NA:NAD NC:XPF NE:XOF NF:AUD NG:NGN NI:NIO NL:EUR NO:NOK NP:NPR NR:AUD NU:NZD NZ:NZD
OM:OMR PA:PAB PE:PEN PF:XPF PG:PGK PH:PHP PK:PKR PL:PLN PM:EUR PN:NZD PR:USD PS:ILS PT:EUR PW:USD PY:PYG QA:QAR RE:EUR RO:RON RS:RSD RU:RUB RW:RWF
SA:SAR SB:SBD SC:SCR SD:SDG SE:SEK SG:SGD SH:SHP SI:EUR SJ:NOK SK:EUR SL:SLE SM:EUR SN:XOF SO:SOS SR:SRD SS:SSP ST:STN SV:USD SX:ANG SY:SYP SZ:SZL
TC:USD TD:XAF TF:EUR TG:XOF TH:THB TJ:TJS TK:NZD TL:USD TM:TMT TN:TND TO:TOP TR:TRY TT:TTD TV:AUD TW:TWD TZ:TZS UA:UAH UG:UGX UM:USD US:USD UY:UYU
UZ:UZS VA:EUR VC:XCD VE:VES VG:USD VI:USD VN:VND VU:VUV WF:XPF WS:WST XK:EUR YE:YER YT:EUR ZA:ZAR ZM:ZMW ZW:ZWG"""
CURRENCY = dict(x.split(":") for x in _MAP.split())


def currency(country):
    return CURRENCY.get(str(country or "").upper(), "USD")


def rates(c=None):
    """{"rates": {code: per USD}, "updated": unix}; refreshed from the source at most every 12 hours, kept in settings."""
    if _mem["d"] and time.time() - _mem["at"] < 600:
        return _mem["d"]
    def load(c):
        d = core.setting(c, "fx_rates", None)
        if isinstance(d, str):
            try:
                d = json.loads(d)
            except ValueError:
                d = None
        if not d or time.time() - d.get("fetched", 0) > 12 * 3600:
            fresh = fetch()
            if fresh:
                d = fresh
                core.set_setting(c, "fx_rates", d)
        return d or {"rates": {"USD": 1.0}, "updated": 0, "fetched": 0}
    if c is None:
        with core.tx() as c2:
            d = load(c2)
    else:
        d = load(c)
    _mem.update(at=time.time(), d=d)
    return d


def fetch():
    return fetch_main() or fetch_backup()


def fetch_backup():
    try:
        with urllib.request.urlopen(urllib.request.Request(BACKUP, headers={"User-Agent": "Econarca/1"}), timeout=8) as r:
            j = json.load(r)
        rates = {k: float(v) for k, v in (j.get("rates") or {}).items()}
        if rates:
            rates["USD"] = 1.0
            return {"rates": rates, "updated": int(time.mktime(time.strptime(j.get("date", "1970-01-01"), "%Y-%m-%d"))), "fetched": time.time(),
                    "source": "ECB via Frankfurter"}
    except Exception:
        return None
    return None


def fetch_main():
    try:
        with urllib.request.urlopen(urllib.request.Request(SOURCE, headers={"User-Agent": "Econarca/1"}), timeout=8) as r:
            j = json.load(r)
        if j.get("result") == "success" and isinstance(j.get("rates"), dict):
            return {"rates": {k: float(v) for k, v in j["rates"].items()}, "updated": int(j.get("time_last_update_unix", 0)), "fetched": time.time(),
                    "source": "ExchangeRate-API"}
    except Exception:
        return None
    return None


def rate(code, c=None):
    return rates(c)["rates"].get(code)


def local(micro_usdc, country, c=None):
    """(amount in the local currency, currency code), or None when there is no rate or the currency is USD."""
    code = currency(country)
    r = rate(code, c)
    if not r or code == "USD":
        return None
    return micro_usdc / core.UNIT * r, code


def fmt(value, code):
    if value >= 1000:
        s = f"{value:,.0f}"
    elif value >= 1:
        s = f"{value:,.2f}"
    else:
        s = f"{value:.4f}"
    return f"{s} {code}"
