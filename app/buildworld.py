"""Build app/data/world.json from open data: Natural Earth shapes (world-atlas, 1:50m) and the world-countries list.
Usage: python -m app.buildworld <folder holding countries-50m.json and countries.json>"""
import json, sys
from pathlib import Path

from . import world as W
from .i18n import LANGS


def decode(topo):
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for a in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in a:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(idx):
        out = []
        for i in idx:
            pts = arcs[i] if i >= 0 else arcs[~i][::-1]
            out.extend(pts[1:] if out else pts)
        return out

    geo = {}
    for g in topo["objects"]["countries"]["geometries"]:
        if g.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        geo.setdefault(g.get("id") or g["properties"]["name"], []).extend([[ring(r) for r in p] for p in polys])
    return geo


def rel(out):
    """SVG path with relative steps, one decimal: about half the size of absolute coordinates."""
    x0, y0 = round(out[0][0], 1), round(out[0][1], 1)
    seg = []
    for x, y in out[1:]:
        x, y = round(x, 1), round(y, 1)
        seg.append(f"{round(x - x0, 1):g},{round(y - y0, 1):g}")
        x0, y0 = x, y
    return f"M{round(out[0][0], 1):g},{round(out[0][1], 1):g}l" + " ".join(seg) + "z"


def build(src):
    geo = decode(json.loads((src / "countries-50m.json").read_text(encoding="utf-8")))
    countries, n3 = {}, {}
    for r in json.loads((src / "countries.json").read_text(encoding="utf-8")):
        cont = W.continent_of(r)
        if not cont or not (r.get("independent") or r["cca2"] in W.EXTRA):
            continue
        code = r["cca2"]
        known = [W.LANG3[k] for k in (r.get("languages") or {}) if k in W.LANG3]
        lang = next((k for k in known if k in LANGS), known[0] if known else "en")     # a language the site already speaks comes first
        lang = W.fix_lang(r["cca2"], lang)
        nat = r["name"].get("native") or {}
        native = next((v["common"] for k3, v in nat.items() if W.LANG3.get(k3) == lang), None) \
            or next((v["common"] for v in nat.values()), r["name"]["common"])        # the name in the country's own language and script
        countries[code] = {"name": r["name"]["common"], "native": native, "cont": cont, "capital": (r.get("capital") or [""])[0],
                           "lang": W.fix_lang(code, lang), "lat": r["latlng"][0], "lon": r["latlng"][1]}
        if r.get("ccn3"):
            n3[r["ccn3"]] = code
    if "XK" in countries:
        n3["Kosovo"] = "XK"
    maps = {}
    for cont, (lat0, lon0, l0, l1, b0, b1) in W.VIEW.items():
        xs, ys = [], []
        for gid, polys in geo.items():
            code = n3.get(gid)
            if not code or countries[code]["cont"] != cont:
                continue
            for poly in polys:
                o = poly[0]
                if l0 <= sum(p[0] for p in o) / len(o) <= l1 and b0 <= sum(p[1] for p in o) / len(o) <= b1:
                    for lon, lat in o:
                        x, y = W.project(lat0, lon0, lat, lon)
                        xs.append(x)
                        ys.append(y)
        padx, pady = (max(xs) - min(xs)) * .03, (max(ys) - min(ys)) * .03
        minx, maxy = min(xs) - padx, max(ys) + pady
        scale = 1000 / (max(xs) + padx - minx)
        h = round((maxy - min(ys) + pady) * scale)

        def P(lon, lat):
            x, y = W.project(lat0, lon0, lat, lon)
            return (x - minx) * scale, (maxy - y) * scale

        def path(polys, tol, keep_one=False):
            d, best = [], ("", 0)
            for poly in polys:
                pts = [P(*p) for p in poly[0]]
                if not any(-40 <= x <= 1040 and -40 <= y <= h + 40 for x, y in pts):
                    continue
                for ri, ring in enumerate(poly):
                    pts = [P(*p) for p in ring]
                    out = [pts[0]]
                    for p in pts[1:]:
                        if abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) >= tol:
                            out.append(p)
                    s = rel(out)
                    w = max(p[0] for p in pts) - min(p[0] for p in pts) + max(p[1] for p in pts) - min(p[1] for p in pts)
                    if ri == 0 and w > best[1]:
                        best = (s if len(out) >= 3 else "", w)
                    if len(out) >= 4 and w >= 3:
                        d.append(s)
            if not d and keep_one and best[0]:
                d.append(best[0])
            return "".join(d), best[1]

        m = {"h": h, "paths": {}, "bg": "", "pts": {}, "cities": {}}
        bg = []
        for gid, polys in geo.items():
            code = n3.get(gid)
            if code and countries[code]["cont"] == cont:
                d, size = path(polys, 2.0, True)
                if d:
                    m["paths"][code] = d
                x, y = P(countries[code]["lon"], countries[code]["lat"])
                m["pts"][code] = [round(min(max(x, 12), 988), 1), round(min(max(y, 12), h - 12), 1), 1 if (size < 26 or not d) else 0]
            else:
                d, _ = path(polys, 5.0)
                if d:
                    bg.append(d)
        for code, c in countries.items():
            if c["cont"] == cont:
                if code not in m["pts"]:
                    x, y = P(c["lon"], c["lat"])
                    m["pts"][code] = [round(min(max(x, 12), 988), 1), round(min(max(y, 12), h - 12), 1), 1]
                if code in W.CITIES:
                    m["cities"][code] = [[n, *[round(v, 1) for v in P(lon, lat)]] for n, lat, lon in W.CITIES[code]]
        m["bg"] = "".join(bg)
        maps[cont] = m
    world_svg(geo, n3, countries)
    W.DATA.parent.mkdir(exist_ok=True)
    W.DATA.write_text(json.dumps({"countries": countries, "maps": maps}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("world: %d countries; map sizes kB: %s" % (len(countries), {k: len(json.dumps(v)) // 1024 for k, v in maps.items()}))


def world_svg(geo, n3, countries):
    """One world map for the town design: every country as its own path, equirectangular, 2000 x 1000 (latitudes 84 N to 60 S)."""
    W_, H_, top, bottom = 2000, 1000, 84.0, -60.0

    def P(lon, lat):
        return (lon + 180) / 360 * W_, (top - lat) / (top - bottom) * H_

    out = []
    for gid, polys in geo.items():
        code = n3.get(gid)
        d = []
        for poly in polys:
            for ring in poly[:1]:
                lons = [lon for lon, _ in ring]
                if max(lons) - min(lons) > 180:          # crosses the 180 degree line (Russia, Fiji): unwrap instead of dropping it
                    east = sum(1 for v in lons if v > 0) * 2 >= len(lons)
                    ring = [((lon + 360 if east and lon < 0 else lon - 360 if not east and lon > 0 else lon), lat) for lon, lat in ring]
                pts = [P(lon, max(min(lat, top), bottom)) for lon, lat in ring]
                keep = [pts[0]]
                for p in pts[1:]:
                    if abs(p[0] - keep[-1][0]) + abs(p[1] - keep[-1][1]) >= 1.2:
                        keep.append(p)
                if len(keep) >= 4:
                    d.append(rel(keep))
        if not d:
            continue
        cont = countries[code]["cont"] if code in countries else ""
        attr = ' data-c="%s"' % code if code else ""
        out.append('<path class="land k-%s"%s d="%s"/>' % (cont, attr, "".join(d)))
    pins = "".join(f'<circle class="pin" data-c="{k}" cx="{P(v["lon"], v["lat"])[0]:.1f}" cy="{P(v["lon"], v["lat"])[1]:.1f}" r="3"/>' for k, v in countries.items())
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" class="wmap-svg"><g class="lands">%s</g><g class="pins">%s</g></svg>' % (W_, H_, "".join(out), pins)
    (W.DATA.parent.parent / "static").mkdir(exist_ok=True)
    (W.DATA.parent.parent / "static" / "world.svg").write_text(svg, encoding="utf-8")
    print("world.svg: %d kB" % (len(svg) // 1024))


if __name__ == "__main__":
    build(Path(sys.argv[1]))