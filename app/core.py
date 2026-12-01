"""Econarca core: database, double-entry ledger, fees and the order life cycle. All money is micro-USDC (BIGINT)."""
import hashlib, hmac, re, secrets
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from . import world

VERSION = "0.121.7"
UNIT = 1_000_000
CONDITIONS = {"new": "New", "new_other": "New, other (open box)", "refurbished": "Refurbished", "used": "Used", "for_parts": "For parts or not working"}
MARKETS = {"remote": "Remote services", "onsite": "On-site work", "shop": "Shops", "personal": "Personal items", "local": "Local",
           "property": "Houses and apartments", "vehicles": "Cars and vehicles"}
MARKET_INFO = {
    "remote": "Design, code, translation, teaching: work delivered online.",
    "onsite": "Builders, plumbers, electricians, cleaners: work done at your address.",
    "shop": "New goods from citizens' own storefronts.",
    "personal": "Second-hand things, sold citizen to citizen.",
    "local": "Food, produce and services near you.",
    "property": "Apartments, houses, land and offices, for sale or for rent, from owners and agencies.",
    "vehicles": "Cars, motorbikes, vans and parts, from owners and dealers.",
}
CATEGORIES = {      # main categories of the whole platform; keys stay stable, new ones are added at the end of each market
    "remote": {"design": "Design", "programming": "Programming", "writing": "Writing and translation", "teaching": "Teaching",
               "business": "Business and accounting", "media": "Photo and video", "software": "Software and apps", "marketing": "Marketing and social media",
               "legal": "Legal and paperwork", "audio": "Music and audio", "support": "Admin and customer support"},
    "onsite": {"building": "Building and repairs", "plumbing": "Plumbing", "electrical": "Electrical", "painting": "Painting",
               "fitting": "Kitchens and fitting", "garden": "Garden", "cleaning": "Cleaning", "moving": "Moving and transport", "repair": "Appliance and phone repair",
               "beauty": "Hair and beauty", "care": "Care and childminding", "events": "Events and catering", "it": "Computer help", "auto": "Car repair"},
    "shop": {"home": "Home", "clothing": "Clothing", "crafts": "Crafts", "food": "Food and drink", "electronics": "Electronics", "beauty": "Beauty",
             "software": "Software licences", "phones": "Phones and accessories", "computers": "Computers and tablets", "appliances": "Home appliances",
             "furniture": "Furniture", "garden": "Garden and DIY", "tools": "Tools", "kids": "Baby and kids", "toys": "Toys and games", "sport": "Sport and outdoors",
             "health": "Health and care", "jewellery": "Jewellery and watches", "shoes": "Shoes and bags", "books": "Books, films and music",
             "instruments": "Musical instruments", "pets": "Pet supplies", "office": "Office and school", "auto": "Car parts and accessories",
             "art": "Art and collectables", "industrial": "Industrial and business", "gifts": "Party and gifts"},
    "personal": {"sport": "Bikes and sport", "electronics": "Electronics", "music": "Music", "books": "Books", "furniture": "Furniture", "clothing": "Clothing",
                 "phones": "Phones and accessories", "computers": "Computers and tablets", "kids": "Baby and kids", "toys": "Toys and games",
                 "home": "Home and garden", "collectables": "Art and collectables"},
    "local": {"bakery": "Bakery", "produce": "Fruit and vegetables", "dairy": "Dairy and eggs", "meals": "Meals", "preserves": "Honey and preserves",
              "drinks": "Drinks", "meat": "Meat and fish", "flowers": "Flowers and plants", "crafts": "Local crafts"},
    "property": {"apartment": "Apartments", "house": "Houses", "land": "Land", "office": "Offices and shops", "room": "Rooms", "holiday": "Holiday homes"},
    "vehicles": {"car": "Cars", "motorbike": "Motorbikes", "van": "Vans and trucks", "farm": "Farm machines", "parts": "Parts and accessories", "boat": "Boats"},
}
PLATFORM_BP = {"remote": 500, "onsite": 300, "shop": 300, "personal": 200, "local": 150, "property": 100, "vehicles": 150}
# extra details asked for each market; shown as a table on the listing and used in search
ATTRS = {
    "property": [("deal", "For sale or rent", ["sale", "rent"]), ("rooms", "Rooms", None), ("area", "Area (m²)", None), ("floor", "Floor", None),
                 ("year", "Year built", None), ("heating", "Heating", None)],
    "vehicles": [("make", "Make", None), ("model", "Model", None), ("year", "Year", None), ("km", "Kilometres", None),
                 ("fuel", "Fuel", ["petrol", "diesel", "hybrid", "electric", "lpg", "other"]), ("gearbox", "Gearbox", ["manual", "automatic"])],
}
ATTR_WORDS = {"sale": "For sale", "rent": "For rent, per month", "petrol": "Petrol", "diesel": "Diesel", "hybrid": "Hybrid", "electric": "Electric",
              "lpg": "LPG", "other": "Other", "manual": "Manual", "automatic": "Automatic"}


def clean_attrs(market, form):
    out = {}
    for key, _, choices in ATTRS.get(market, []):
        v = str(form.get("a_" + key, "")).strip()[:60]
        if choices is not None and v not in choices:
            v = ""
        if v:
            out[key] = v
    return out
FAUCET = 1000 * UNIT
SUPPORT_EMAIL = "support@econarca.com"
pool = None


class Insufficient(Exception):
    pass


def init(dsn):
    global pool
    pool = ConnectionPool(dsn, min_size=1, max_size=10, kwargs={"row_factory": dict_row}, open=True)
    with pool.connection() as c:
        with c.transaction():
            c.execute("SELECT pg_advisory_xact_lock(727001)")   # workers start together; only one applies the schema at a time
            c.execute((Path(__file__).parent / "schema.sql").read_text())
            # the whole planet is in the table; only some countries are open (active). Names follow the data file, the open switch is kept.
            with c.cursor() as cur:
                cur.executemany(
                    "INSERT INTO nations(slug,name,code,continent,lang,active) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (slug) DO UPDATE "
                    "SET name=EXCLUDED.name, code=EXCLUDED.code, continent=EXCLUDED.continent, lang=EXCLUDED.lang",
                    [(k.lower(), v["name"], k, v["cont"], v["lang"], k in world.FIRST_OPEN) for k, v in world.load()["countries"].items()])
            unused = ("code IS NULL AND NOT EXISTS (SELECT 1 FROM users u WHERE u.nation_id=n.id) "
                      "AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.nation_id=n.id)")
            c.execute("DELETE FROM accounts a WHERE a.kind='nation' AND a.balance=0 AND NOT EXISTS (SELECT 1 FROM entries e WHERE e.account_id=a.id) "
                      "AND a.owner_id IN (SELECT n.id FROM nations n WHERE " + unused + ")")
            c.execute("DELETE FROM nations n WHERE " + unused + " AND NOT EXISTS (SELECT 1 FROM accounts a WHERE a.kind='nation' AND a.owner_id=n.id)")
            c.execute("INSERT INTO accounts (kind, owner_id) SELECT 'nation', id FROM nations ON CONFLICT (kind, owner_id) DO NOTHING")
            c.execute("INSERT INTO settings(key, value) VALUES ('platform_bp', %s) ON CONFLICT (key) DO NOTHING", (Jsonb(PLATFORM_BP),))
            if not c.execute("SELECT 1 FROM settings WHERE key='open_europe_v1'").fetchone():      # one-time: every European country is open
                c.execute("UPDATE nations SET active=true WHERE continent='eu' AND code IS NOT NULL")
                c.execute("INSERT INTO settings(key, value) VALUES ('open_europe_v1', %s)", (Jsonb(True),))
            fill_addresses(c)
            if not c.execute("SELECT 1 FROM settings WHERE key='open_world_v1'").fetchone():       # one-time, 29 Nov 2026: every country on every continent is open
                c.execute("UPDATE nations SET active=true WHERE code IS NOT NULL")
                c.execute("INSERT INTO settings(key, value) VALUES ('open_world_v1', %s)", (Jsonb(True),))
            if not c.execute("SELECT 1 FROM settings WHERE key='open_world_v2'").fetchone():       # one-time: the territories added with Central America and the Caribbean
                c.execute("UPDATE nations SET active=true WHERE code IS NOT NULL")
                c.execute("INSERT INTO settings(key, value) VALUES ('open_world_v2', %s)", (Jsonb(True),))


@contextmanager
def tx():
    with pool.connection() as conn:
        with conn.transaction():
            yield conn


def to_micro(text):
    try:
        v = Decimal(str(text).replace(",", ".").strip())
    except InvalidOperation:
        raise ValueError("Enter a valid amount")
    if v <= 0 or v > 1_000_000:
        raise ValueError("Amount must be between 0.01 and 1,000,000")
    return int((v * UNIT).to_integral_value())


def usdc(v):
    return f"{(v or 0) / UNIT:,.2f}"


PW_N = 2 ** 17            # scrypt cost (OWASP 2025: N=2^17, r=8, p=1, about 128 MiB per hash); older hashes are upgraded at sign-in


def hash_pw(pw):
    salt = secrets.token_bytes(16)
    return f"s{PW_N.bit_length() - 1}${salt.hex()}$" + hashlib.scrypt(pw.encode(), salt=salt, n=PW_N, r=8, p=1, maxmem=2 ** 28).hex()


def _pw_parts(stored):
    parts = stored.split("$")
    if len(parts) == 3 and parts[0].startswith("s"):
        return 2 ** int(parts[0][1:]), parts[1], parts[2]
    salt, digest = parts                                     # first format: N=2^14
    return 2 ** 14, salt, digest


def check_pw(pw, stored):
    try:
        n, salt, digest = _pw_parts(stored)
        if n > 2 ** 20:
            return False
        return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=n, r=8, p=1, maxmem=2 ** 28).hex(), digest)
    except Exception:
        return False


def pw_outdated(stored):
    try:
        return _pw_parts(stored)[0] < PW_N
    except Exception:
        return True


def account(c, kind, owner_id=0):
    r = c.execute("SELECT id FROM accounts WHERE kind=%s AND owner_id=%s", (kind, owner_id)).fetchone()
    if r:
        return r["id"]
    return c.execute("INSERT INTO accounts(kind, owner_id) VALUES (%s,%s) ON CONFLICT (kind, owner_id) DO UPDATE SET kind=EXCLUDED.kind RETURNING id",
                     (kind, owner_id)).fetchone()["id"]


def acct(c, cur, kind, owner_id=0):
    """The account of this kind in the money of an order or listing: test USDC, or real USDC ('usdc') kept in separate accounts."""
    return account(c, kind + "_usdc" if cur == "usdc" else kind, owner_id)


def balance(c, kind, owner_id=0):
    return c.execute("SELECT balance FROM accounts WHERE id=%s", (account(c, kind, owner_id),)).fetchone()["balance"]


def transfer(c, kind, ref, legs):
    """Move money between accounts. legs = [(from_account, to_account, amount)]. Every transfer sums to zero."""
    legs = [(f, t, int(a)) for f, t, a in legs if int(a) > 0]
    if not legs:
        return None
    ids = sorted({x for f, t, _ in legs for x in (f, t)})
    c.execute("SELECT id FROM accounts WHERE id = ANY(%s) ORDER BY id FOR UPDATE", (ids,))
    txid = c.execute("INSERT INTO txs(kind, ref) VALUES (%s,%s) RETURNING id", (kind, ref)).fetchone()["id"]
    try:
        for f, t, a in legs:
            c.execute("UPDATE accounts SET balance = balance - %s WHERE id=%s", (a, f))
            c.execute("UPDATE accounts SET balance = balance + %s WHERE id=%s", (a, t))
            c.execute("INSERT INTO entries(tx_id, account_id, amount) VALUES (%s,%s,%s),(%s,%s,%s)", (txid, f, -a, txid, t, a))
    except psycopg.errors.CheckViolation:
        raise Insufficient()
    return txid


def platform_bp(c):
    """Platform commission per market in basis points. Stored in settings so the admin console can change it; capped at 10%."""
    r = c.execute("SELECT value FROM settings WHERE key='platform_bp'").fetchone()
    return {k: min(max(int((r["value"] if r else {}).get(k, v)), 0), 1000) for k, v in PLATFORM_BP.items()}


def nation_by_code(c, code):
    return c.execute("SELECT * FROM nations WHERE code=%s AND active", (str(code or "").upper()[:2],)).fetchone()


def fees(market, price, nation, bp=None):
    bp = bp or PLATFORM_BP
    tax_bp = {"remote": nation["tax_services_bp"], "onsite": nation["tax_goods_bp"], "shop": nation["tax_goods_bp"],
              "local": nation["tax_goods_bp"] // 2, "personal": 0, "property": nation["tax_goods_bp"] // 2, "vehicles": nation["tax_goods_bp"] // 2}[market]
    return price * bp[market] // 10000, price * tax_bp // 10000


# words a personal address cannot be, because the site already uses them
RESERVED = set("admin api feed menu guide groups group businesses business shop shops firm c me my orders order wallet world nations stats transparency ranks court customs "
               "invite login register logout lang places passport messages market markets listing listings profile static media healthz tour enter sitemap robots "
               "econarca support help about terms privacy contact home index search settings account www mail root null undefined og case square world ui llms court".split())
ADDRESS = re.compile(r"[a-z0-9][a-z0-9_-]{2,29}")


def slugify(text, limit=30):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(text).lower().replace("ł", "l").replace("đ", "d").replace("ø", "o").replace("ß", "ss"))
    s = re.sub(r"[^a-z0-9]+", "-", "".join(ch for ch in s if not unicodedata.combining(ch))).strip("-")
    return s[:limit].strip("-")


def free_handle(c, base):
    base = slugify(base) or "citizen"
    if len(base) < 3:
        base += "-citizen"
    cand, k = base, 1
    while cand in RESERVED or c.execute("SELECT 1 FROM users WHERE handle=%s", (cand,)).fetchone():
        k += 1
        cand = f"{base[:26]}-{k}"
    return cand


def set_handle(c, uid, wanted):
    """A citizen chooses the address of their public page: econarca.com/<address>."""
    w = str(wanted).strip().lower()
    if not ADDRESS.fullmatch(w):
        raise ValueError("Use 3 to 30 letters, digits or hyphens for your address.")
    if w in RESERVED or c.execute("SELECT 1 FROM users WHERE handle=%s AND id<>%s", (w, uid)).fetchone():
        raise ValueError("This address is taken. Choose another.")
    c.execute("UPDATE users SET handle=%s WHERE id=%s", (w, uid))
    return w


def _slug_taken(c, slug, nation_id, shop_id):
    return c.execute("SELECT 1 FROM shops s JOIN users u ON u.id=s.owner_id WHERE s.slug=%s AND u.nation_id=%s AND s.id<>%s", (slug, nation_id, shop_id)).fetchone()


def free_slug(c, base, nation_id, shop_id=0):
    base = slugify(base, 40) or "business"
    if len(base) < 3:
        base += "-business"
    cand, k = base, 1
    while _slug_taken(c, cand, nation_id, shop_id):
        k += 1
        cand = f"{base[:36]}-{k}"
    return cand


def set_slug(c, shop_id, owner_id, wanted):
    """The address of a business page: econarca.com/<country>/<address>."""
    w = str(wanted).strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{2,39}", w):
        raise ValueError("Use 3 to 40 letters, digits or hyphens for the address of your business.")
    nation = c.execute("SELECT nation_id FROM users WHERE id=%s", (owner_id,)).fetchone()["nation_id"]
    if _slug_taken(c, w, nation, shop_id):
        raise ValueError("This address is taken. Choose another.")
    c.execute("UPDATE shops SET slug=%s WHERE id=%s AND owner_id=%s", (w, shop_id, owner_id))
    return w


def fill_addresses(c):
    """Give every citizen and business without a readable address one made from its name."""
    n = 0
    for u in c.execute("SELECT id, display_name FROM users WHERE handle IS NULL AND NOT deleted ORDER BY id").fetchall():
        c.execute("UPDATE users SET handle=%s WHERE id=%s", (free_handle(c, u["display_name"]), u["id"]))
        n += 1
    for s in c.execute("SELECT s.id, s.name, u.nation_id FROM shops s JOIN users u ON u.id=s.owner_id WHERE s.slug IS NULL ORDER BY s.id").fetchall():
        c.execute("UPDATE shops SET slug=%s WHERE id=%s", (free_slug(c, s["name"], s["nation_id"], s["id"]), s["id"]))
        n += 1
    return n


def register(c, email, pw, name, country, lang="en", referred_by=None, city="", profession="citizen"):
    email = email.strip().lower()
    if "@" not in email or len(email) > 200:
        raise ValueError("Enter a valid email address")
    if len(pw) < 8:
        raise ValueError("Password must be at least 8 characters")
    if not name.strip():
        raise ValueError("Enter a display name")
    if c.execute("SELECT 1 FROM users WHERE email=%s", (email,)).fetchone():
        raise ValueError("This email is already registered")
    nation = nation_by_code(c, country)
    if not nation:
        raise ValueError("Choose a country that is open")
    if profession not in world.PROFESSIONS:
        profession = "citizen"
    uid = c.execute("INSERT INTO users(email,pw_hash,display_name,nation_id,lang,country,referred_by,city,profession) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (email, hash_pw(pw), name.strip()[:60], nation["id"], lang, nation["code"], referred_by, city.strip()[:120], profession)).fetchone()["id"]
    account(c, "user", uid)
    c.execute("UPDATE users SET handle=%s WHERE id=%s", (free_handle(c, name), uid))
    return uid


DUMMY_HASH = hash_pw("not-a-real-password")


def login(c, email, pw, ip=""):
    """Return the user id, or None for a wrong email or password. Five wrong tries for one email (30 from one address) lock sign-in for 15 minutes."""
    email = email.strip().lower()[:200]
    n = c.execute("SELECT COUNT(*) FILTER (WHERE email=%s) AS e, COUNT(*) FILTER (WHERE ip=%s) AS i FROM login_fails "
                  "WHERE at > now() - interval '15 minutes'", (email, ip)).fetchone()
    if n["e"] >= 5 or n["i"] >= 30:
        raise ValueError("Too many attempts. Wait 15 minutes and try again.")
    u = c.execute("SELECT id, pw_hash, suspended FROM users WHERE email=%s", (email,)).fetchone()
    if check_pw(pw, u["pw_hash"] if u else DUMMY_HASH) and u:        # the dummy hash keeps the timing the same for unknown emails
        if u["suspended"]:
            raise ValueError("This account is suspended. Write to support@econarca.com.")
        if pw_outdated(u["pw_hash"]):
            c.execute("UPDATE users SET pw_hash=%s WHERE id=%s", (hash_pw(pw), u["id"]))
        return u["id"]
    c.execute("INSERT INTO login_fails(email, ip) VALUES (%s,%s)", (email, ip[:60]))
    c.execute("DELETE FROM login_fails WHERE at < now() - interval '1 day'")
    return None


def change_password(c, uid, old, new):
    u = c.execute("SELECT pw_hash FROM users WHERE id=%s", (uid,)).fetchone()
    if not u or not check_pw(old, u["pw_hash"]):
        raise ValueError("The current password is wrong.")
    if len(new) < 8:
        raise ValueError("Password must be at least 8 characters")
    c.execute("UPDATE users SET pw_hash=%s WHERE id=%s", (hash_pw(new), uid))


def setting(c, key, default=None):
    r = c.execute("SELECT value FROM settings WHERE key=%s", (key,)).fetchone()
    return r["value"] if r else default


def set_setting(c, key, value):
    c.execute("INSERT INTO settings(key, value) VALUES (%s,%s) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=now()", (key, Jsonb(value)))


def audit(c, admin_id, action, target, before, after, reason):
    """Append-only record of every admin change. Nothing in the app updates or deletes these rows."""
    c.execute("INSERT INTO audit(admin_id, action, target, before, after, reason) VALUES (%s,%s,%s,%s,%s,%s)",
              (admin_id, action, str(target)[:120], Jsonb(before), Jsonb(after), reason.strip()[:500]))


def settle(c, oid, release):
    """Admin decision on a disputed order, until the citizen court exists: pay the seller (release) or return the money to the buyer."""
    o = c.execute("UPDATE orders SET status=%s, updated_at=now() WHERE id=%s AND status='disputed' RETURNING *", ("completed" if release else "refunded", oid)).fetchone()
    if not o:
        raise ValueError("This order is not in dispute.")
    esc = account(c, "escrow")
    if release:
        pay_out(c, o)
    else:
        give_back(c, o, "order_refunded")
    return o


def faucet(c, uid):
    desk = setting(c, "faucet", {"on": True, "amount": 1000})
    if not desk.get("on", True):
        raise ValueError("The test USDC desk is closed for now.")
    amount = min(max(int(desk.get("amount", 1000)), 1), 10000) * UNIT
    if not c.execute("UPDATE users SET faucet_used=true WHERE id=%s AND NOT faucet_used RETURNING id", (uid,)).fetchone():
        raise ValueError("Test USDC was already claimed for this account")
    transfer(c, "faucet", f"user:{uid}", [(account(c, "faucet"), account(c, "user", uid), amount)])


GOODS = ("shop", "personal")
DUTY_MAX_BP = 500
RELEASE_DAYS = 7
SERVICES = ("remote", "onsite")


def parse_stages(f, market):
    """Up to four named stages from the listing form; shares in whole percent that add up to 100. Empty means one payment."""
    out = []
    for i in range(1, 5):
        name, pct = f.get(f"st_name{i}", "").strip()[:60], f.get(f"st_pct{i}", "").strip()
        if not name and not pct:
            continue
        if not name or not pct.isdigit():
            raise ValueError("Each stage needs a name and a share in percent.")
        out.append({"name": name, "pct": int(pct)})
    if not out:
        return []
    if market not in SERVICES:
        raise ValueError("Stages are for services and on-site work only.")
    if len(out) < 2 or any(s["pct"] < 5 for s in out) or sum(s["pct"] for s in out) != 100:
        raise ValueError("Use two to four stages of at least 5% each that add up to 100%.")
    return out


def pay_out(c, o):
    """Release everything still in escrow for this order: the seller's part, the commission, the tax and any import duty."""
    esc = acct(c, o.get("currency"), "escrow")
    fee, tax = o["platform_fee"] - o["fee_released"], o["nation_tax"] - o["tax_released"]
    transfer(c, "order_released", f"order:{o['id']}", [
        (esc, acct(c, o.get("currency"), "user", o["seller_id"]), o["price"] - o["released"] - fee - tax),
        (esc, acct(c, o.get("currency"), "platform"), fee),
        (esc, acct(c, o.get("currency"), "nation", o["nation_id"]), tax)] + duty_leg(c, esc, o))
    if o["stages"]:
        c.execute("UPDATE orders SET stages=%s, released=price, fee_released=platform_fee, tax_released=nation_tax WHERE id=%s",
                  (Jsonb([dict(s, done=True) for s in o["stages"]]), o["id"]))
    try:                                            # business sale: the invoice is issued at this moment, with today's rates
        from . import invoices
        with c.transaction():
            invoices.issue(c, o)
    except Exception:
        pass                                        # never block a payout; the hourly catch-up issues it later


def give_back(c, o, kind):
    """Return to the buyer what was not released yet. If stages were already paid, the order closes as completed for the part that was done."""
    back = o["price"] - o["released"] + o["import_duty"]
    transfer(c, kind, f"order:{o['id']}", [(acct(c, o.get("currency"), "escrow"), acct(c, o.get("currency"), "user", o["buyer_id"]), back)])
    if o["released"]:
        c.execute("UPDATE orders SET status='completed', returned=%s, price=released, platform_fee=fee_released, nation_tax=tax_released, import_duty=0 WHERE id=%s",
                  (back, o["id"]))


def release_stage(c, oid, buyer_id, i):
    """The buyer accepts one stage of the work: that share leaves escrow, with its part of the commission and tax."""
    o = c.execute("SELECT * FROM orders WHERE id=%s AND buyer_id=%s AND status IN ('paid','delivered') FOR UPDATE", (oid, buyer_id)).fetchone()
    st = (o or {}).get("stages") or []
    if not o or not 0 <= i < len(st) or st[i].get("done"):
        raise ValueError("This stage cannot be released.")
    if any(not s.get("done") for s in st[:i]):
        raise ValueError("Release the stages in order.")
    if i == len(st) - 1:                        # the last stage closes the order and settles the rounding
        return confirm(c, oid, buyer_id)
    a = st[i]["amount"]
    fee, tax = o["platform_fee"] * a // o["price"], o["nation_tax"] * a // o["price"]
    esc = acct(c, o.get("currency"), "escrow")
    transfer(c, "stage_released", f"order:{oid}:{i + 1}", [(esc, acct(c, o.get("currency"), "user", o["seller_id"]), a - fee - tax),
                                                         (esc, acct(c, o.get("currency"), "platform"), fee), (esc, acct(c, o.get("currency"), "nation", o["nation_id"]), tax)])
    st[i]["done"] = True
    c.execute("UPDATE orders SET stages=%s, released=released+%s, fee_released=fee_released+%s, tax_released=tax_released+%s, updated_at=now() WHERE id=%s",
              (Jsonb(st), a, fee, tax, oid))


def duty_leg(c, esc, o):
    return [(esc, acct(c, o.get("currency"), "nation", o["buyer_nation_id"]), o["import_duty"])] if o["import_duty"] else []


def import_duty(c, buyer_id, listing):
    """What a buyer would pay in duty for a listing row that carries market, price and the seller's nation_id."""
    bn = c.execute("SELECT n.id, n.name, n.import_duty_bp FROM users u JOIN nations n ON n.id=u.nation_id WHERE u.id=%s", (buyer_id,)).fetchone()
    if not bn or bn["id"] == listing["nation_id"] or listing["market"] not in GOODS:
        return 0, bn["name"] if bn else ""
    return listing["price"] * bn["import_duty_bp"] // 10000, bn["name"]


def auto_release(c):
    """Inspection window: a delivered order that the buyer neither confirms nor disputes is released to the seller after 7 days."""
    rows = c.execute("SELECT id, buyer_id FROM orders WHERE status='delivered' AND updated_at < now() - make_interval(days => %s) ORDER BY id LIMIT 50", (RELEASE_DAYS,)).fetchall()
    for o in rows:
        confirm(c, o["id"], o["buyer_id"])
    return len(rows)


def delete_account(c, uid, pw):
    u = c.execute("SELECT * FROM users WHERE id=%s FOR UPDATE", (uid,)).fetchone()
    if not u or not check_pw(pw, u["pw_hash"]):
        raise ValueError("The current password is wrong.")
    if u["is_admin"]:
        raise ValueError("An admin account cannot be deleted from the website.")
    if c.execute("SELECT 1 FROM orders WHERE (buyer_id=%s OR seller_id=%s) AND status IN ('paid','delivered','disputed')", (uid, uid)).fetchone():
        raise ValueError("Finish or cancel your open orders first.")
    left = balance(c, "user", uid)
    if left:                                    # pilot: unused test USDC goes back to the test desk it came from
        transfer(c, "account_closed", f"user:{uid}", [(account(c, "user", uid), account(c, "faucet"), left)])
    c.execute("UPDATE listings SET active=false, deleted=true WHERE seller_id=%s", (uid,))
    c.execute("UPDATE listings SET shop_id=NULL WHERE seller_id=%s", (uid,))
    c.execute("UPDATE users SET handle=NULL WHERE id=%s", (uid,))
    c.execute("DELETE FROM shops WHERE owner_id=%s", (uid,))
    from . import city, club, firm
    club.gone(c, uid)
    firm.gone(c, uid)
    city.gone(c, uid)
    c.execute("DELETE FROM messages WHERE lo=%s OR hi=%s", (uid, uid))
    c.execute("DELETE FROM contacts WHERE lo=%s OR hi=%s", (uid, uid))
    c.execute("DELETE FROM qualifications WHERE user_id=%s", (uid,))
    c.execute("DELETE FROM cv_items WHERE user_id=%s", (uid,))
    c.execute("UPDATE users SET open_to_work=false, work_note=%s WHERE id=%s", ("", uid))
    c.execute("DELETE FROM likes WHERE user_id=%s", (uid,))
    c.execute("DELETE FROM votes WHERE voter_id=%s", (uid,))
    c.execute("DELETE FROM candidates ca USING elections e WHERE e.id=ca.election_id AND e.status='open' AND ca.user_id=%s", (uid,))
    c.execute("UPDATE nations SET governor_id=NULL WHERE governor_id=%s", (uid,))
    c.execute("UPDATE users SET email=%s, pw_hash='!', display_name='Deleted citizen', bio='', skills='', city='', headline='', photo='', "
              "socials='{}', suspended=true, suspended_reason='account deleted', deleted=true WHERE id=%s", (f"deleted-{uid}@deleted.invalid", uid))


def buy(c, listing_id, buyer_id, variant=""):
    l = c.execute("SELECT l.*, u.nation_id FROM listings l JOIN users u ON u.id=l.seller_id WHERE l.id=%s AND l.active FOR UPDATE OF l", (listing_id,)).fetchone()
    if not l:
        raise ValueError("Listing not found")
    if l["seller_id"] == buyer_id:
        raise ValueError("You cannot buy your own listing")
    if l["stock"] is not None and l["stock"] <= 0:
        raise ValueError("Sold out. Ask the seller when it is back.")
    if l.get("currency") == "usdc":
        from . import chain
        chain.check_open(c)
    opts = [" / ".join(v for v in (x.get("colour", ""), x.get("size", "")) if v) for x in (l["variants"] or [])]
    if opts and variant not in opts:
        raise ValueError("Choose the colour or size first.")
    if variant:
        l = dict(l, title=f"{l['title']} ({variant})"[:160])
    if l["stock"] is not None:
        c.execute("UPDATE listings SET stock=stock-1 WHERE id=%s", (l["id"],))
    nation = c.execute("SELECT * FROM nations WHERE id=%s", (l["nation_id"],)).fetchone()
    pf, nt = fees(l["market"], l["price"], nation, platform_bp(c))
    oid = c.execute("INSERT INTO orders(listing_id,buyer_id,seller_id,market,title,price,platform_fee,nation_tax,nation_id,status) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'paid') RETURNING id",
                    (l["id"], buyer_id, l["seller_id"], l["market"], l["title"], l["price"], pf, nt, l["nation_id"])).fetchone()["id"]
    # customs: goods bought from another country pay an import duty to the buyer's country, on top of the price
    bn = c.execute("SELECT n.id, n.import_duty_bp FROM users u JOIN nations n ON n.id=u.nation_id WHERE u.id=%s", (buyer_id,)).fetchone()
    duty = l["price"] * bn["import_duty_bp"] // 10000 if bn["id"] != l["nation_id"] and l["market"] in GOODS else 0
    c.execute("UPDATE orders SET import_duty=%s, buyer_nation_id=%s WHERE id=%s", (duty, bn["id"], oid))
    if l["stages"]:
        parts = [{"name": s["name"], "amount": l["price"] * s["pct"] // 100, "done": False} for s in l["stages"]]
        parts[-1]["amount"] = l["price"] - sum(p["amount"] for p in parts[:-1])
        c.execute("UPDATE orders SET stages=%s WHERE id=%s", (Jsonb(parts), oid))
    c.execute("UPDATE orders SET currency=%s WHERE id=%s", (l.get("currency") or "test", oid))
    transfer(c, "order_paid", f"order:{oid}", [(acct(c, l.get("currency"), "user", buyer_id), acct(c, l.get("currency"), "escrow"), l["price"] + duty)])
    return oid


def deliver(c, oid, seller_id, carrier="", number=""):
    if not c.execute("UPDATE orders SET status='delivered', ship_status='delivered', tracking_carrier=COALESCE(NULLIF(%s,''), tracking_carrier), "
                     "tracking_number=COALESCE(NULLIF(%s,''), tracking_number), updated_at=now() "
                     "WHERE id=%s AND seller_id=%s AND status='paid' RETURNING id", (carrier[:40], number[:60], oid, seller_id)).fetchone():
        raise ValueError("This order cannot be marked as delivered")


def confirm(c, oid, buyer_id):
    o = c.execute("UPDATE orders SET status='completed', updated_at=now() WHERE id=%s AND buyer_id=%s AND status IN ('paid','delivered','disputed') RETURNING *",
                  (oid, buyer_id)).fetchone()
    if not o:
        raise ValueError("This order cannot be confirmed")
    pay_out(c, o)


def refund(c, oid, seller_id):
    o = c.execute("UPDATE orders SET status='refunded', updated_at=now() WHERE id=%s AND seller_id=%s AND status IN ('paid','delivered','disputed') RETURNING *",
                  (oid, seller_id)).fetchone()
    if not o:
        raise ValueError("This order cannot be refunded")
    give_back(c, o, "order_refunded")


def cancel(c, oid, buyer_id):
    """The buyer takes the order back before anything was delivered; the money returns from escrow in full."""
    o = c.execute("UPDATE orders SET status='cancelled', updated_at=now() WHERE id=%s AND buyer_id=%s AND status='paid' RETURNING *", (oid, buyer_id)).fetchone()
    if not o:
        raise ValueError("Only an order that was not delivered yet can be cancelled.")
    give_back(c, o, "order_cancelled")


def dispute(c, oid, buyer_id, reason):
    """The buyer says something is wrong. The money stays in escrow until the seller refunds, the buyer confirms, or a court decides."""
    reason = reason.strip()[:1000]
    if len(reason) < 10:
        raise ValueError("Say what went wrong, in a sentence or two.")
    if not c.execute("UPDATE orders SET status='disputed', dispute_reason=%s, disputed_by=%s, updated_at=now() "
                     "WHERE id=%s AND buyer_id=%s AND status IN ('paid','delivered') RETURNING id", (reason, buyer_id, oid, buyer_id)).fetchone():
        raise ValueError("This order cannot be disputed.")


def solvency(c):
    r = c.execute("SELECT COALESCE(SUM(balance),0) AS total, COALESCE(SUM(balance) FILTER (WHERE kind IN ('user','escrow','nation','platform')),0) AS held, "
                  "COALESCE(SUM(balance) FILTER (WHERE kind LIKE '%%\\_usdc'),0) AS usdc_held, COALESCE(-SUM(balance) FILTER (WHERE kind='chain'),0) AS usdc_in, "
                  "COALESCE(-SUM(balance) FILTER (WHERE kind='faucet'),0) AS issued, "
                  "COALESCE(SUM(balance) FILTER (WHERE kind='user'),0) AS users, COALESCE(SUM(balance) FILTER (WHERE kind='escrow'),0) AS escrow, "
                  "COALESCE(SUM(balance) FILTER (WHERE kind='nation'),0) AS nations, COALESCE(SUM(balance) FILTER (WHERE kind='platform'),0) AS platform "
                  "FROM accounts").fetchone()
    bad = c.execute("SELECT COUNT(*) AS n FROM (SELECT tx_id FROM entries GROUP BY tx_id HAVING SUM(amount) <> 0) x").fetchone()["n"]
    return {**r, "unbalanced_txs": bad, "ok": r["total"] == 0 and bad == 0}


# ---------------------------------------------------------------- main feed quota (G11)
def feed_limit(c, uid):
    """How many listings a citizen may send to the main feed in 24 hours (more for businesses with a shop page)."""
    from . import kyc
    w = kyc.window(c, uid)
    if w:                                           # identity not verified yet: once every two days
        return w[0]
    shop = c.execute("SELECT 1 FROM shops WHERE owner_id=%s", (uid,)).fetchone()
    return int(setting(c, "feed_daily_shop" if shop else "feed_daily", 20 if shop else 10) or 0)


def feed_used(c, uid):
    from . import kyc
    w = kyc.window(c, uid)
    hours = w[1] if w else 24
    return c.execute(f"SELECT COUNT(*) AS n FROM listings WHERE seller_id=%s AND feed_at > now() - interval '{hours} hours'", (uid,)).fetchone()["n"]


def feed_claim(c, uid, lid, want):
    """Put a listing in the main feed if the daily quota allows. Returns False when the quota stopped it (it stays in the shop and in search)."""
    row = c.execute("SELECT feed_at FROM listings WHERE id=%s AND seller_id=%s", (lid, uid)).fetchone()
    if not row:
        return True
    if not want:
        c.execute("UPDATE listings SET in_feed=false WHERE id=%s", (lid,))
        return True
    if row["feed_at"] is not None:
        c.execute("UPDATE listings SET in_feed=true WHERE id=%s", (lid,))
        return True
    if feed_used(c, uid) >= feed_limit(c, uid):
        c.execute("UPDATE listings SET in_feed=false WHERE id=%s", (lid,))
        return False
    c.execute("UPDATE listings SET in_feed=true, feed_at=now() WHERE id=%s", (lid,))
    return True



# ---------------------------------------------------------------- product details (G9)
def clean_extra(c, uid, form):
    """SKU, stock, condition, colours and sizes, shop category and template fields from a listing form."""
    out = {}
    out["sku"] = " ".join(str(form.get("sku", "")).split())[:80]
    st = str(form.get("stock", "")).strip()
    if st and (not st.isdigit() or len(st) > 7):
        raise ValueError("Stock must be a whole number, or empty if you do not count it.")
    out["stock"] = int(st) if st else None
    out["cond"] = form.get("cond", "") if form.get("cond", "") in CONDITIONS else ""
    out["currency"] = "usdc" if form.get("currency") == "usdc" and setting(c, "real_usdc", False) else ("keep" if form.get("currency") is None else "test")
    split = lambda k: [x.strip()[:30] for x in str(form.get(k, "")).replace(";", ",").split(",") if x.strip()][:20]
    colours, sizes = split("colours"), split("sizes")
    out["variants"] = [{"colour": a, "size": b} for a in (colours or [""]) for b in (sizes or [""])] if (colours or sizes) else []
    name = " ".join(str(form.get("shop_cat", "")).split())[:60]
    out["shop_cat_id"] = c.execute("INSERT INTO shop_cats(owner_id, name) VALUES (%s,%s) ON CONFLICT (owner_id, name) DO UPDATE SET name=EXCLUDED.name RETURNING id",
                                   (uid, name)).fetchone()["id"] if name else None
    extra = None
    tid = str(form.get("template", ""))
    if tid.isdigit():
        extra = {"t:_tpl": tid}
        tpl = c.execute("SELECT fields FROM shop_templates WHERE id=%s AND owner_id=%s", (int(tid), uid)).fetchone()
        for i, fd in enumerate((tpl or {}).get("fields") or []):
            v = str(form.get(f"t_{i}", "")).strip()[:200]
            if fd.get("choices") and v and v not in fd["choices"]:
                v = ""
            if fd.get("required") and not v:
                raise ValueError(f"Fill in: {fd['label']}")
            if v:
                extra["t:" + fd["label"][:60]] = v
        out["template"] = int(tid) if tpl else None
    out["extra"] = extra
    return out


def save_extra(c, lid, x):
    c.execute("UPDATE listings SET sku=%s, stock=%s, cond=%s, variants=%s, shop_cat_id=%s WHERE id=%s",
              (x["sku"], x["stock"], x["cond"], Jsonb(x["variants"]), x["shop_cat_id"], lid))
    if x.get("currency") in ("test", "usdc"):
        c.execute("UPDATE listings SET currency=%s WHERE id=%s", (x["currency"], lid))
    if x["extra"] is not None:                      # a template was used: its fields replace the old template fields
        c.execute("UPDATE listings SET attrs=(SELECT COALESCE(jsonb_object_agg(k, v), '{}'::jsonb) FROM jsonb_each(attrs) e(k, v) WHERE k NOT LIKE 't:%%') || %s WHERE id=%s",
                  (Jsonb(x["extra"]), lid))
