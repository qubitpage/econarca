"""Cities: every city of a country has a public page; once three real citizens live there they elect a mayor every month."""
from datetime import datetime, timezone

from . import gov

MIN_CITIZENS = 3


def key(name):
    return " ".join(str(name).split()).lower()[:120]


def people(c, nation_id, k):
    return c.execute("SELECT id, display_name, profession, photo, is_demo, city FROM users WHERE nation_id=%s AND lower(city)=%s AND NOT deleted AND NOT suspended "
                     "ORDER BY is_demo, id LIMIT 200", (nation_id, k)).fetchall()


def real(c, nation_id, k):
    return c.execute("SELECT COUNT(*) AS n FROM users WHERE nation_id=%s AND lower(city)=%s AND NOT is_demo AND NOT deleted AND NOT suspended", (nation_id, k)).fetchone()["n"]


def tally(c, e, title):
    rows = c.execute("SELECT ca.id, ca.user_id, u.display_name, COUNT(v.voter_id) AS votes FROM city_candidates ca JOIN users u ON u.id=ca.user_id "
                     "LEFT JOIN city_votes v ON v.candidate_id=ca.id WHERE ca.election_id=%s GROUP BY ca.id, u.display_name", (e["id"],)).fetchall()
    pool = [r for r in rows if r["votes"] > 0]
    winner = max(pool, key=lambda r: (r["votes"], -r["id"])) if pool else None
    c.execute("UPDATE city_elections SET status='closed', winner_id=%s WHERE id=%s", (winner["user_id"] if winner else None, e["id"]))
    if winner:
        c.execute("INSERT INTO mayors(nation_id, city, mayor_id) VALUES (%s,%s,%s) ON CONFLICT (nation_id, city) DO UPDATE SET mayor_id=EXCLUDED.mayor_id",
                  (e["nation_id"], e["city"], winner["user_id"]))
        gov.note(c, e["nation_id"], "election", "{name} was elected mayor of {city}.", winner["user_id"], {"name": winner["display_name"], "city": title})
    return winner


def election(c, nation_id, k, title):
    """The open election of a city. Closes an expired one and opens the next; same calendar as the governor's election."""
    c.execute("SELECT pg_advisory_xact_lock(727200, hashtext(%s))", (f"{nation_id}:{k}",))
    e = c.execute("SELECT * FROM city_elections WHERE nation_id=%s AND city=%s AND status='open'", (nation_id, k)).fetchone()
    if e and e["closes_at"] <= datetime.now(timezone.utc):
        tally(c, e, title)
        e = None
    if not e:
        e = c.execute("INSERT INTO city_elections(nation_id, city, closes_at) VALUES (%s,%s,%s) RETURNING *", (nation_id, k, gov.next_close())).fetchone()
    return e


def _resident(c, uid, nation_id, k):
    u = c.execute("SELECT id, display_name FROM users WHERE id=%s AND nation_id=%s AND lower(city)=%s AND NOT is_demo", (uid, nation_id, k)).fetchone()
    if not u:
        raise ValueError("Only citizens who live in this city can do that.")
    if real(c, nation_id, k) < MIN_CITIZENS:
        raise ValueError("A mayor is elected once three citizens live here.")
    return u


def stand(c, nation_id, name, uid, statement):
    k = key(name)
    u = _resident(c, uid, nation_id, k)
    e = election(c, nation_id, k, name)
    r = c.execute("INSERT INTO city_candidates(election_id, user_id, statement) VALUES (%s,%s,%s) ON CONFLICT (election_id, user_id) "
                  "DO UPDATE SET statement=EXCLUDED.statement RETURNING (xmax = 0) AS fresh", (e["id"], uid, statement.strip()[:600])).fetchone()
    if r["fresh"]:
        gov.note(c, nation_id, "candidate", "{name} is standing for mayor of {city}.", uid, {"name": u["display_name"], "city": name})


def withdraw(c, nation_id, name, uid):
    k = key(name)
    e = election(c, nation_id, k, name)
    c.execute("DELETE FROM city_candidates WHERE election_id=%s AND user_id=%s", (e["id"], uid))


def vote(c, nation_id, name, uid, candidate_id):
    k = key(name)
    _resident(c, uid, nation_id, k)
    e = election(c, nation_id, k, name)
    if not c.execute("SELECT 1 FROM city_candidates WHERE id=%s AND election_id=%s", (candidate_id, e["id"])).fetchone():
        raise ValueError("This candidate is not on the list.")
    c.execute("INSERT INTO city_votes(election_id, voter_id, candidate_id) VALUES (%s,%s,%s) ON CONFLICT (election_id, voter_id) "
              "DO UPDATE SET candidate_id=EXCLUDED.candidate_id", (e["id"], uid, candidate_id))


def gone(c, uid):
    c.execute("DELETE FROM city_votes WHERE voter_id=%s", (uid,))
    c.execute("DELETE FROM city_candidates ca USING city_elections e WHERE e.id=ca.election_id AND e.status='open' AND ca.user_id=%s", (uid,))
    c.execute("UPDATE mayors SET mayor_id=NULL WHERE mayor_id=%s", (uid,))


def view(c, nation_id, name, uid=None):
    k = key(name)
    ppl = people(c, nation_id, k)
    n = sum(1 for p in ppl if not p["is_demo"])
    out = {"people": ppl, "real": n, "open": n >= MIN_CITIZENS, "need": MIN_CITIZENS, "election": None, "candidates": [], "my_vote": None, "voters": 0,
           "mayor": c.execute("SELECT u.id, u.display_name, u.profession FROM mayors m JOIN users u ON u.id=m.mayor_id WHERE m.nation_id=%s AND m.city=%s", (nation_id, k)).fetchone(),
           "resident": bool(uid and any(p["id"] == uid for p in ppl))}
    if out["open"]:
        e = election(c, nation_id, k, name)
        out["election"] = e
        out["candidates"] = c.execute("SELECT ca.*, u.display_name, (SELECT COUNT(*) FROM city_votes v WHERE v.candidate_id=ca.id) AS votes FROM city_candidates ca "
                                      "JOIN users u ON u.id=ca.user_id WHERE ca.election_id=%s ORDER BY votes DESC, ca.id", (e["id"],)).fetchall()
        mine = c.execute("SELECT candidate_id FROM city_votes WHERE election_id=%s AND voter_id=%s", (e["id"], uid)).fetchone() if uid else None
        out["my_vote"] = mine["candidate_id"] if mine else None
        out["voters"] = c.execute("SELECT COUNT(*) AS n FROM city_votes WHERE election_id=%s", (e["id"],)).fetchone()["n"]
    return out
