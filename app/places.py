"""Localities of every open country, down to villages, from GeoNames (geonames.org, CC BY 4.0).
Loaded into the places table once per country and searched by name, with commune and county to tell namesakes apart."""
import io, os, sys, unicodedata, urllib.request, zipfile

from . import core

BASE = "https://download.geonames.org/export/dump/"
SKIP = {"PPLH", "PPLW", "PPLQ", "PPLX", "PPLCH"}          # historical, destroyed, abandoned, quarters of a town
PREFIXES = ("Comuna ", "Municipiul ", "Oraş ", "Oraș ", "Oras ", "Judeţul ", "Județul ")
PLAIN = str.maketrans({"ł": "l", "đ": "d", "ø": "o", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i", "ð": "d", "þ": "th"})
BIG = 15000                                              # towns from this size are also found by their other names (Munich, München)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s).lower().translate(PLAIN))
    return " ".join("".join(ch for ch in s if not unicodedata.combining(ch)).replace(",", " ").split())


def _short(s):
    for p in PREFIXES:
        if s.startswith(p):
            return s[len(p):]
    return s


def label(r):
    """What is written on the passport: the name alone when it is unique in the country, otherwise with commune and county."""
    parts = [r["name"]]
    if r.get("dup", 2) > 1:
        if r["a2"] and norm(r["a2"]) != norm(r["name"]):
            parts.append(r["a2"])
        if r["a1"] and norm(r["a1"]) != norm(r["name"]):
            parts.append(r["a1"])
    return ", ".join(parts)


SELECT = "SELECT p.*, (SELECT COUNT(*) FROM places d WHERE d.cc=p.cc AND d.key=p.key) AS dup FROM places p "


def search(c, cc, q, limit=40):
    cc, q = str(cc or "").upper()[:2], norm(q)[:80].replace("%", "").replace("_", "").replace("\\", "")
    if len(q) < 2 or not cc:
        return []
    order = " ORDER BY (p.key=%s) DESC, p.pop DESC, p.a1, p.a2, p.name LIMIT %s"
    rows = c.execute(SELECT + "WHERE p.cc=%s AND p.key LIKE %s" + order, (cc, q + "%", q, limit)).fetchall()
    words = q.split()
    for i in range(len(words) - 1, 0, -1):                # "padureni ciurila", "padureni cluj": name first, then commune or county
        if rows:                                          # a name of several words ("Satu Mare") was already found as written
            break
        name, rest = " ".join(words[:i]), words[i:]
        sql = SELECT + "WHERE p.cc=%s AND p.key LIKE %s" + "".join(" AND p.akey LIKE %s" for _ in rest) + order
        more = c.execute(sql, (cc, name + "%", *["%" + w + "%" for w in rest], name, limit)).fetchall()
        rows = [r for r in more if r["key"] == name] or more
    if len(rows) < limit:
        seen = {r["id"] for r in rows}
        rows += [r for r in c.execute(SELECT + "WHERE p.cc=%s AND p.alt <> '' AND p.alt LIKE %s ORDER BY p.pop DESC LIMIT 5", (cc, "%," + q + "%")).fetchall()
                 if r["id"] not in seen]
    return [{"id": r["id"], "label": label(r), "name": r["name"], "sub": ", ".join(x for x in (r["a2"], r["a1"]) if x and norm(x) != norm(r["name"]))}
            for r in rows[:limit]]


def match(c, cc, place_id, city):
    """The place a citizen picked, if the id belongs to their country and the text still names it."""
    if not str(place_id or "").isdigit():
        return None
    r = c.execute(SELECT + "WHERE p.id=%s AND p.cc=%s", (int(place_id), str(cc or "").upper()[:2])).fetchone()
    return r["id"] if r and norm(label(r)) == norm(city) else None


def _fetch(name, cache):
    path = os.path.join(cache, name)
    if not os.path.exists(path):
        urllib.request.urlretrieve(BASE + name, path + ".part")
        os.replace(path + ".part", path)
    return path


def admin_names(cache):
    a1, a2 = {}, {}
    for fn, d in (("admin1CodesASCII.txt", a1), ("admin2Codes.txt", a2)):
        with open(_fetch(fn, cache), encoding="utf-8") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) >= 2:
                    name = _short(p[1])
                    d[p[0]] = name[:-7] if d is a1 and name.endswith(" County") else name      # "Cluj County" -> "Cluj"
    return a1, a2


def load_country(c, cc, cache, a1, a2):
    path, n = _fetch(cc + ".zip", cache), 0
    c.execute("DELETE FROM places WHERE cc=%s", (cc,))
    with zipfile.ZipFile(path) as z, z.open(cc + ".txt") as raw, c.cursor() as cur:
        with cur.copy("COPY places(id,cc,name,key,a1,a2,akey,pop,lat,lon,alt) FROM STDIN") as cp:
            for line in io.TextIOWrapper(raw, encoding="utf-8"):
                p = line.rstrip("\n").split("\t")
                if len(p) < 15 or p[6] != "P" or p[7] in SKIP or not p[1].strip():
                    continue
                n1, n2 = a1.get(f"{cc}.{p[10]}", ""), a2.get(f"{cc}.{p[10]}.{p[11]}", "")
                pop = min(int(p[14] or 0), 2_000_000_000)
                alt = ("," + ",".join(sorted({norm(x) for x in p[3].split(",") if x})))[:800] if pop >= BIG else ""
                cp.write_row((int(p[0]), cc, p[1][:120], norm(p[1])[:120], n1[:80], n2[:80], norm(n2 + " " + n1)[:170], pop, float(p[4]), float(p[5]), alt))
                n += 1
    c.execute("INSERT INTO places_loaded(cc, n) VALUES (%s,%s) ON CONFLICT (cc) DO UPDATE SET n=EXCLUDED.n, at=now()", (cc, n))
    return n


def load(cache, only=None, again=False):
    os.makedirs(cache, exist_ok=True)
    with core.tx() as c:
        want = [r["code"] for r in c.execute("SELECT code FROM nations WHERE active AND code IS NOT NULL ORDER BY code").fetchall()]
        have = {r["cc"] for r in c.execute("SELECT cc FROM places_loaded").fetchall()}
    todo = [cc for cc in want if (not only or cc in only) and (again or cc not in have)]
    if not todo:
        return 0
    a1, a2 = admin_names(cache)
    total = 0
    for cc in todo:
        try:
            with core.tx() as c:
                n = load_country(c, cc, cache, a1, a2)
            total += n
            print(f"places: {cc} {n}", flush=True)
        except Exception as e:                            # one missing country file must not stop the others
            print(f"places: {cc} failed: {e}", flush=True)
    return total


if __name__ == "__main__":
    core.init(os.environ["DATABASE_URL"])
    only = set(os.environ.get("PLACES_ONLY", "").upper().split()) or None
    print("places: loaded %d localities" % load(sys.argv[1] if len(sys.argv) > 1 else "/var/cache/econarca-places", only, os.environ.get("PLACES_AGAIN") == "1"))
    core.pool.close()
