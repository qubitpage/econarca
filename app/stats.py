"""Statistics office: public numbers of the whole economy, drawn as small charts."""
from . import adminops, core


WEEKS = 12


def prices(c, nation_id=None):
    """Average price of completed orders per market and week (last 12 weeks), and a price index:
    each week, the mean of every market's average price against its first week with trade, first week = 100."""
    nat = " AND nation_id=%s" if nation_id else ""
    arg = (nation_id,) if nation_id else ()
    weeks = [r["w"] for r in c.execute("SELECT (date_trunc('week', current_date) - make_interval(weeks => g))::date AS w "
                                         "FROM generate_series(%s, 0, -1) g", (WEEKS - 1,)).fetchall()]
    rows = c.execute("SELECT market, date_trunc('week', updated_at)::date AS w, AVG(price)::bigint AS avg, COUNT(*) AS n FROM orders "
                     "WHERE status='completed' AND updated_at >= %s" + nat + " GROUP BY 1, 2", (weeks[0], *arg)).fetchall()
    cell = {(r["market"], r["w"]): r for r in rows}
    series = {m: [cell.get((m, w)) for w in weeks] for m in core.MARKETS}
    base = {m: next((x["avg"] for x in v if x and x["avg"]), 0) for m, v in series.items()}
    index = []
    for i, w in enumerate(weeks):
        parts = [series[m][i]["avg"] / base[m] for m in core.MARKETS if base[m] and series[m][i] and series[m][i]["avg"]]
        index.append({"w": w, "v": round(100 * sum(parts) / len(parts), 1) if parts else None})
    usd = {m: [round(x["avg"] / 1_000_000, 2) if x and x["avg"] else None for x in v] for m, v in series.items()}
    return {"weeks": weeks, "series": series, "usd": usd, "index": index, "last": next((x["v"] for x in reversed(index) if x["v"] is not None), None)}


def office(c, code=""):
    s = core.solvency(c)
    n = c.execute("SELECT id, code, name, lang FROM nations WHERE code=%s AND active", (code.upper(),)).fetchone() if code else None
    nat = " AND o.nation_id=%s" % int(n["id"]) if n else ""
    days = c.execute(
        "SELECT d::date AS day, (SELECT COUNT(*) FROM users u WHERE NOT u.is_demo AND u.created_at::date = d::date" + (" AND u.nation_id=%d" % int(n["id"]) if n else "") + ") AS citizens, "
        "(SELECT COUNT(*) FROM orders o WHERE o.status='completed' AND o.updated_at::date = d::date" + nat + ") AS orders, "
        "(SELECT COALESCE(SUM(o.price),0) FROM orders o WHERE o.status='completed' AND o.updated_at::date = d::date" + nat + ") AS volume "
        "FROM generate_series(current_date - 29, current_date, interval '1 day') d ORDER BY d").fetchall()
    markets = c.execute("SELECT market, COUNT(*) AS orders, COALESCE(AVG(price),0)::bigint AS avg_price, COALESCE(SUM(price),0) AS volume "
                        "FROM orders o WHERE status='completed'" + nat + " GROUP BY market").fetchall()
    vol30 = sum(d["volume"] for d in days)
    balances = [r["balance"] for r in c.execute("SELECT balance FROM accounts WHERE kind='user'").fetchall()]
    people = c.execute("SELECT COUNT(*) FILTER (WHERE NOT is_demo) AS real, COUNT(*) FILTER (WHERE is_demo) AS demo FROM users").fetchone()
    return {"s": s, "days": days, "markets": {m["market"]: m for m in markets}, "vol30": vol30, "velocity": (vol30 / s["held"]) if s["held"] else 0,
            "gini": adminops.gini(balances), "people": people, "countries": c.execute("SELECT COUNT(*) AS n FROM nations WHERE active").fetchone()["n"],
            "n": n, "prices": prices(c, n["id"] if n else None),
            "traded": c.execute("SELECT DISTINCT n.code, n.name FROM orders o JOIN nations n ON n.id=o.nation_id WHERE o.status='completed' AND n.code IS NOT NULL").fetchall()}