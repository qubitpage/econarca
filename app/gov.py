"""Government of a country: the monthly election of a governor and of the council, candidates, proposals, votes, taxes and the public gazette.

The council is elected by the citizens, not appointed: in the same monthly election every citizen has one council vote, and the four
council candidates with the most votes take the seats. One vote each means a group that is not the majority can still win a seat,
so the council speaks for more of the country than the governor alone."""
from datetime import datetime, timedelta, timezone

TAX_LIMITS = {"services": (100, 500), "goods": (50, 200)}      # basis points; the same limits are enforced by the database
COUNCIL_SEATS = 4
OFFICES = ("governor", "council")


def next_close(now=None):
    """Elections close at 00:00 UTC on the first day of a month, never less than 7 days away."""
    now = now or datetime.now(timezone.utc)
    y, m = (now.year + (now.month == 12), now.month % 12 + 1)
    d = datetime(y, m, 1, tzinfo=timezone.utc)
    if d - now < timedelta(days=7):
        d = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc)
    return d


def note(c, nation_id, kind, body, actor_id=None, args=None):
    """Publish a line in the gazette. With args, body is an English template such as "{name} was elected governor."; the
    template and its values are kept so the line is shown in each reader's language, and the English text is kept as body."""
    import json
    args = {k: str(v) for k, v in (args or {}).items()}
    text = body.format(**args) if args else body
    c.execute("INSERT INTO gazette(nation_id, actor_id, kind, body, tkey, targs) VALUES (%s,%s,%s,%s,%s,%s)",
              (nation_id, actor_id, kind, text[:400], body if args else "", json.dumps(args)))


def line(g, t):
    """A gazette line in the reader's language: the stored template translated, then filled with its values."""
    key = g.get("tkey") or ""
    if not key:
        return t(g["body"])
    try:
        return t(key).format(**(g.get("targs") or {}))
    except (KeyError, IndexError, ValueError):
        return g["body"]


def tally(c, e):
    """Close an election. When a real citizen stands and real citizens vote, demo candidates and demo votes are not counted.
    Real votes count one per person: accounts registered from the same network count once together, suspended accounts not at all."""
    rows = c.execute("SELECT ca.id, ca.user_id, u.display_name, u.is_demo, COUNT(v.voter_id) AS votes, "
                     "COUNT(DISTINCT COALESCE(NULLIF(vu.reg_ip_hash, ''), 'u' || vu.id)) FILTER (WHERE NOT vu.is_demo AND NOT vu.suspended) AS real_votes FROM candidates ca JOIN users u ON u.id=ca.user_id "
                     "LEFT JOIN votes v ON v.candidate_id=ca.id LEFT JOIN users vu ON vu.id=v.voter_id "
                     "WHERE ca.election_id=%s AND ca.accepted AND ca.office='governor' GROUP BY ca.id, u.display_name, u.is_demo ORDER BY ca.id", (e["id"],)).fetchall()
    real = [r for r in rows if not r["is_demo"] and r["real_votes"] > 0]
    pool = [(r["real_votes"], r) for r in real] if real else [(r["votes"], r) for r in rows if r["votes"] > 0]
    winner = max(pool, key=lambda p: (p[0], -p[1]["id"]))[1] if pool else None
    c.execute("UPDATE elections SET status='closed', winner_id=%s WHERE id=%s", (winner["user_id"] if winner else None, e["id"]))
    if winner:
        c.execute("UPDATE nations SET governor_id=%s WHERE id=%s", (winner["user_id"], e["nation_id"]))
        note(c, e["nation_id"], "election", "{name} was elected governor.", winner["user_id"], {"name": winner["display_name"]})
    else:
        note(c, e["nation_id"], "election", "The election closed without votes. The office stays as it was.")
    _tally_council(c, e, winner["user_id"] if winner else None)
    return winner


def _tally_council(c, e, governor_id):
    """The four council candidates with the most votes take the seats (real votes first, as for the governor). Ties go to who stood first."""
    rows = c.execute("SELECT ca.id, ca.user_id, u.display_name, u.is_demo, COUNT(v.voter_id) AS votes, "
                     "COUNT(DISTINCT COALESCE(NULLIF(vu.reg_ip_hash, ''), 'u' || vu.id)) FILTER (WHERE NOT vu.is_demo AND NOT vu.suspended) AS real_votes FROM candidates ca JOIN users u ON u.id=ca.user_id "
                     "LEFT JOIN council_votes v ON v.candidate_id=ca.id LEFT JOIN users vu ON vu.id=v.voter_id "
                     "WHERE ca.election_id=%s AND ca.accepted AND ca.office='council' AND NOT u.deleted AND NOT u.suspended "
                     "GROUP BY ca.id, u.display_name, u.is_demo ORDER BY ca.id", (e["id"],)).fetchall()
    rows = [r for r in rows if r["user_id"] != governor_id]
    real = [r for r in rows if not r["is_demo"] and r["real_votes"] > 0]
    pool = [(r["real_votes"], r) for r in real] if real else [(r["votes"], r) for r in rows if r["votes"] > 0]
    if not pool:
        note(c, e["nation_id"], "council", "No council candidate received votes. The council stays as it was.")
        return []
    seats = [r for _, r in sorted(pool, key=lambda p: (-p[0], p[1]["id"]))[:COUNCIL_SEATS]]
    seat_council(c, e["nation_id"], [r["user_id"] for r in seats], {r["user_id"]: v for v, r in pool})
    note(c, e["nation_id"], "council", "Elected to the council: {names}.", None, {"names": ", ".join(r["display_name"] for r in seats)})
    return seats


def seat_council(c, nation_id, uids, votes=None):
    """Replace the council of a country with the citizens just elected."""
    g = c.execute("SELECT governor_id FROM nations WHERE id=%s", (nation_id,)).fetchone()["governor_id"]
    c.execute("DELETE FROM council WHERE nation_id=%s", (nation_id,))
    for uid in uids[:COUNCIL_SEATS]:
        c.execute("INSERT INTO council(nation_id, user_id, governor_id, votes) VALUES (%s,%s,%s,%s)", (nation_id, uid, g, (votes or {}).get(uid, 0)))


def election(c, nation_id):
    """The open election of a country. Closes an expired one and opens the next, so no background job is needed."""
    c.execute("SELECT pg_advisory_xact_lock(727100, %s)", (nation_id,))
    e = c.execute("SELECT * FROM elections WHERE nation_id=%s AND status='open'", (nation_id,)).fetchone()
    if e and e["closes_at"] <= datetime.now(timezone.utc):
        tally(c, e)
        e = None
    if not e:
        e = c.execute("INSERT INTO elections(nation_id, closes_at) VALUES (%s,%s) RETURNING *", (nation_id, next_close())).fetchone()
    return e


def _citizen(c, uid, nation_id):
    u = c.execute("SELECT id, display_name, nation_id FROM users WHERE id=%s", (uid,)).fetchone()
    if not u or u["nation_id"] != nation_id:
        raise ValueError("Only citizens of this country can do that.")
    return u


def stand(c, nation_id, uid, statement, office="governor"):
    """Stand for governor or for the council. One office per citizen per election: standing for the other one moves the candidacy."""
    if office not in OFFICES:
        raise ValueError("Unknown action.")
    u = _citizen(c, uid, nation_id)
    e = election(c, nation_id)
    old = c.execute("SELECT office FROM candidates WHERE election_id=%s AND user_id=%s", (e["id"], uid)).fetchone()
    if old and old["office"] != office:
        c.execute("DELETE FROM candidates WHERE election_id=%s AND user_id=%s", (e["id"], uid))     # its votes go with it
    r = c.execute("INSERT INTO candidates(election_id, user_id, statement, office) VALUES (%s,%s,%s,%s) ON CONFLICT (election_id, user_id) "
                  "DO UPDATE SET accepted=true, statement=CASE WHEN EXCLUDED.statement<>'' THEN EXCLUDED.statement ELSE candidates.statement END "
                  "RETURNING (xmax = 0) AS fresh", (e["id"], uid, statement.strip()[:600], office)).fetchone()
    if r["fresh"]:
        note(c, nation_id, "candidate", "{name} is standing for governor." if office == "governor" else "{name} is standing for the council.", uid, {"name": u["display_name"]})


def propose(c, nation_id, by, target, office="governor"):
    """Put another citizen forward for governor or for the council. They appear on the list only after they accept."""
    if office not in OFFICES:
        raise ValueError("Unknown action.")
    _citizen(c, by, nation_id)
    if by == target:
        raise ValueError("To put yourself forward, use Stand as a candidate.")
    try:
        t = _citizen(c, target, nation_id)
    except ValueError:
        raise ValueError("No citizen of this country has that name or number.")
    e = election(c, nation_id)
    if c.execute("SELECT 1 FROM candidates WHERE election_id=%s AND user_id=%s", (e["id"], target)).fetchone():
        raise ValueError("This citizen is already on the list.")
    c.execute("INSERT INTO candidates(election_id, user_id, proposed_by, accepted, office) VALUES (%s,%s,%s,false,%s)", (e["id"], target, by, office))
    return t


def answer(c, nation_id, uid, accept):
    e = election(c, nation_id)
    if accept:
        r = c.execute("UPDATE candidates SET accepted=true WHERE election_id=%s AND user_id=%s AND NOT accepted RETURNING office", (e["id"], uid)).fetchone()
        if r:
            u = _citizen(c, uid, nation_id)
            note(c, nation_id, "candidate", "{name} accepted a proposal and is standing for governor." if r["office"] == "governor" else "{name} is standing for the council.",
                 uid, {"name": u["display_name"]})
            return r["office"]
    else:
        c.execute("DELETE FROM candidates WHERE election_id=%s AND user_id=%s AND NOT accepted", (e["id"], uid))


def withdraw(c, nation_id, uid):
    e = election(c, nation_id)
    c.execute("DELETE FROM candidates WHERE election_id=%s AND user_id=%s", (e["id"], uid))


def vote(c, nation_id, uid, candidate_id):
    _citizen(c, uid, nation_id)
    e = election(c, nation_id)
    ca = c.execute("SELECT office FROM candidates WHERE id=%s AND election_id=%s AND accepted", (candidate_id, e["id"])).fetchone()
    if not ca:
        raise ValueError("This candidate is not on the list.")
    table = "votes" if ca["office"] == "governor" else "council_votes"         # one vote for governor and one for the council
    c.execute(f"INSERT INTO {table}(election_id, voter_id, candidate_id) VALUES (%s,%s,%s) ON CONFLICT (election_id, voter_id) "
              "DO UPDATE SET candidate_id=EXCLUDED.candidate_id", (e["id"], uid, candidate_id))
    return ca["office"]


def set_taxes(c, nation_id, uid, services_bp, goods_bp, duty_bp=None):
    n = c.execute("SELECT * FROM nations WHERE id=%s FOR UPDATE", (nation_id,)).fetchone()
    if not n or n["governor_id"] != uid:
        raise ValueError("Only the governor can change the taxes.")
    (s0, s1), (g0, g1) = TAX_LIMITS["services"], TAX_LIMITS["goods"]
    if not (s0 <= services_bp <= s1 and g0 <= goods_bp <= g1):
        raise ValueError("Taxes must stay inside the limits: services 1 to 5%, goods 0.5 to 2%.")
    duty_bp = n["import_duty_bp"] if duty_bp is None else duty_bp
    if not 0 <= duty_bp <= 500:
        raise ValueError("The import duty must be between 0 and 5%.")
    if duty_bp != n["import_duty_bp"]:
        c.execute("UPDATE nations SET import_duty_bp=%s WHERE id=%s", (duty_bp, nation_id))
        note(c, nation_id, "tax", "Import duty set to {duty}% on goods bought from other countries. New orders only.", uid, {"duty": f"{duty_bp / 100:.1f}"})
    if (services_bp, goods_bp) == (n["tax_services_bp"], n["tax_goods_bp"]):
        return
    c.execute("UPDATE nations SET tax_services_bp=%s, tax_goods_bp=%s WHERE id=%s", (services_bp, goods_bp, nation_id))
    note(c, nation_id, "tax", "Taxes set to {services}% on services and {goods}% on goods. New orders only.", uid, {"services": f"{services_bp / 100:.1f}", "goods": f"{goods_bp / 100:.1f}"})


def view(c, nation_id, uid=None):
    e = election(c, nation_id)
    cands = c.execute("SELECT ca.*, u.display_name, u.profession, u.city, u.is_demo, p.display_name AS proposer, "
                      "(SELECT COUNT(*) FROM votes v WHERE v.candidate_id=ca.id) + (SELECT COUNT(*) FROM council_votes v WHERE v.candidate_id=ca.id) AS votes "
                      "FROM candidates ca JOIN users u ON u.id=ca.user_id "
                      "LEFT JOIN users p ON p.id=ca.proposed_by WHERE ca.election_id=%s ORDER BY votes DESC, ca.id", (e["id"],)).fetchall()
    mine = c.execute("SELECT candidate_id FROM votes WHERE election_id=%s AND voter_id=%s", (e["id"], uid)).fetchone() if uid else None
    mine_k = c.execute("SELECT candidate_id FROM council_votes WHERE election_id=%s AND voter_id=%s", (e["id"], uid)).fetchone() if uid else None
    gov = c.execute("SELECT u.id, u.display_name, u.profession, u.city, u.is_demo, u.photo FROM nations n JOIN users u ON u.id=n.governor_id WHERE n.id=%s",
                    (nation_id,)).fetchone()
    news = c.execute("SELECT * FROM gazette WHERE nation_id=%s ORDER BY id DESC LIMIT 20", (nation_id,)).fetchall()
    return {"election": e, "candidates": [x for x in cands if x["accepted"] and x["office"] == "governor"], "pending": [x for x in cands if not x["accepted"]],
            "council_candidates": [x for x in cands if x["accepted"] and x["office"] == "council"],
            "my_vote": mine["candidate_id"] if mine else None, "my_council_vote": mine_k["candidate_id"] if mine_k else None, "governor": gov, "gazette": news,
            "council_voters": c.execute("SELECT COUNT(*) AS n FROM council_votes WHERE election_id=%s", (e["id"],)).fetchone()["n"],
            "voters": c.execute("SELECT COUNT(*) AS n FROM votes WHERE election_id=%s", (e["id"],)).fetchone()["n"]}