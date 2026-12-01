"""The public money of a country and how it is spent.

Spending goes through budget rounds, five steps, each with a deadline:
  1. Proposals (7 days): any citizen in good standing proposes a use - a grant to a business, public works, training and so on -
     names who receives the money and asks for an amount. Citizens support the proposals they like.
  2. Final five: when the proposal days end, the five proposals with the most support go forward.
  3. Amounts (3 days): the governor, with the council the citizens elected, sets how much each of the five receives, within the round's
     budget (half of the treasury). The amounts stand when the governor and a majority of the council have signed. Without a decision in time,
     the amounts are set automatically in proportion to support.
  4. Citizens' vote (5 days): every citizen votes yes or no on the whole distribution. It passes with at least 51% of the weighted votes and
     at least five voters.
  5. Payment: a passed distribution is paid at once from the treasury to each named citizen (for a business, to its owner), through the ledger,
     where anyone can see it. A refused one leaves the money in the treasury; a new round opens.

Weight: every vote and every support counts with the citizen's standing coefficient, from 1.0 to 3.0. Accounts younger than 14 days or with
no standing count 0. Accounts registered from the same network count once together. The person who would receive money, the governor and the
council cannot support or vote for their own benefit. This makes fake accounts worthless."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from . import core, gov, social

PURPOSES = {
    "business": ("Grants for businesses", "Money to start or grow a citizen's business: tools, stock, a workshop, a website."),
    "newcomers": ("Help for newcomers", "A first push for citizens who have just arrived: their first tools or their first listing."),
    "works": ("Public works", "A job done for everyone in a town or village, paid to the citizen who does it: cleaning, repairs, planting."),
    "training": ("Training and courses", "A course, a lesson or a certificate for citizens who want to learn a trade."),
    "promotion": ("Promotion of local sellers", "Advertising that brings buyers to the country's sellers."),
    "prizes": ("Contests and prizes", "A contest with prizes: best shop, best photo, best review of the month."),
    "community": ("Community and culture", "Events, groups, local newspapers and other things that bring citizens together."),
}
DAYS = {"proposals": 7, "allocation": 3, "vote": 5}
FINALISTS, POT_SHARE, PASS, MIN_VOTERS, MAX_COUNCIL, MIN_AGE_DAYS, MIN_PROPOSER_SCORE = 5, Decimal("0.5"), Decimal("0.51"), 5, 4, 14, 20
STEPS = [("proposals", "Proposals", "Any citizen proposes how to use the money and who receives it. Citizens support the proposals they like."),
         ("final", "Final five", "The five proposals with the most support go forward."),
         ("allocation", "Amounts", "The governor and the council set how much each of the five receives."),
         ("vote", "Citizens' vote", "Every citizen votes on the distribution. At least 51% of the weighted votes decide."),
         ("paid", "Payment", "The money goes from the treasury to each person named, in the public ledger.")]


def _now():
    return datetime.now(timezone.utc)


# ---- who may take part, and with what weight
def weight(c, uid, nation_id):
    """The standing coefficient of a citizen in this country: 0 (does not count) or 1.0 to 3.0."""
    u = c.execute("SELECT id, created_at, is_demo, suspended, deleted, nation_id FROM users WHERE id=%s", (uid,)).fetchone()
    if not u or u["is_demo"] or u["suspended"] or u["deleted"] or u["nation_id"] != nation_id:
        return Decimal(0)
    if u["created_at"] > _now() - timedelta(days=MIN_AGE_DAYS):
        return Decimal(0)
    score = social.standing(c, uid)["score"]
    if score <= 0:
        return Decimal(0)
    return min(Decimal(3), Decimal(1) + Decimal(score) / Decimal(200)).quantize(Decimal("0.01"))


def why_no_weight(c, uid, nation_id):
    u = c.execute("SELECT created_at, is_demo, suspended, nation_id FROM users WHERE id=%s", (uid,)).fetchone()
    if not u or u["nation_id"] != nation_id:
        return "Only citizens of this country take part."
    if u["is_demo"] or u["suspended"]:
        return "This account does not take part."
    if u["created_at"] > _now() - timedelta(days=MIN_AGE_DAYS):
        return "Your voice counts from your 14th day as a citizen."
    return "Your voice counts once you have standing: a completed order, a vote or a jury duty."


def _network(c, uid):
    r = c.execute("SELECT reg_ip_hash FROM users WHERE id=%s", (uid,)).fetchone()
    return (r or {}).get("reg_ip_hash") or ""


def officials(c, nation_id):
    """The governor and the elected council of the country."""
    n = c.execute("SELECT governor_id FROM nations WHERE id=%s", (nation_id,)).fetchone()
    g = n["governor_id"] if n else None
    if not g:
        return None, []
    rows = c.execute("SELECT k.user_id, k.votes, u.display_name, u.photo FROM council k JOIN users u ON u.id=k.user_id "
                     "WHERE k.nation_id=%s AND k.user_id<>%s AND NOT u.deleted AND NOT u.suspended ORDER BY k.votes DESC, k.added_at", (nation_id, g)).fetchall()
    return g, rows


def _conflicted(c, nation_id, uid, beneficiary_ids):
    """True when uid would gain from the decision: a beneficiary, or registered from the same network as one."""
    if uid in beneficiary_ids:
        return True
    net = _network(c, uid)
    if net and beneficiary_ids and c.execute("SELECT 1 FROM users WHERE id = ANY(%s) AND reg_ip_hash=%s", (list(beneficiary_ids), net)).fetchone():
        return True
    return False


# ---- council
def remove_adviser(c, nation_id, by, uid):
    """A council member can step down. Nobody else can remove an elected member; the next election decides."""
    if by != uid:
        raise ValueError("Council members are elected by the citizens. Only the member can step down.")
    if c.execute("DELETE FROM council WHERE nation_id=%s AND user_id=%s RETURNING user_id", (nation_id, uid)).fetchone():
        name = c.execute("SELECT display_name FROM users WHERE id=%s", (uid,)).fetchone()["display_name"]
        gov.note(c, nation_id, "council", "{name} left the council.", by, {"name": name})


# ---- rounds
def live(c, nation_id, lock=False):
    return c.execute("SELECT * FROM budget_rounds WHERE nation_id=%s AND status IN ('proposals','allocation','vote')" + (" FOR UPDATE" if lock else ""), (nation_id,)).fetchone()


def ensure_round(c, nation_id):
    """A country always has one round running; a new one opens when the last one closes."""
    r = live(c, nation_id)
    if r:
        return r
    c.execute("INSERT INTO budget_rounds(nation_id, phase_ends) VALUES (%s,%s) ON CONFLICT DO NOTHING", (nation_id, _now() + timedelta(days=DAYS["proposals"])))
    return live(c, nation_id)


def propose(c, nation_id, uid, purpose, title, body, beneficiary, shop_id, asked):
    r = ensure_round(c, nation_id)
    if r["status"] != "proposals":
        raise ValueError("Proposals are closed for this round. The next round opens after the vote.")
    if weight(c, uid, nation_id) <= 0 or social.standing(c, uid)["score"] < MIN_PROPOSER_SCORE:
        raise ValueError("To propose, you need the rank of Resident (20 points of standing) and 14 days as a citizen.")
    if purpose not in PURPOSES:
        raise ValueError("Choose what the money is for.")
    title, body = " ".join(title.split())[:120], body.strip()[:1500]
    if len(title) < 6 or len(body) < 30:
        raise ValueError("Give the proposal a title and explain in a few sentences what the money pays for and what citizens get.")
    if c.execute("SELECT 1 FROM round_uses WHERE round_id=%s AND author_id=%s AND NOT withdrawn", (r["id"], uid)).fetchone():
        raise ValueError("You already have a proposal in this round.")
    if shop_id:
        s = c.execute("SELECT owner_id FROM shops WHERE id=%s", (shop_id,)).fetchone()
        if not s:
            raise ValueError("That business page does not exist.")
        beneficiary = s["owner_id"]
    b = c.execute("SELECT id, display_name FROM users WHERE id=%s AND nation_id=%s AND NOT is_demo AND NOT deleted AND NOT suspended", (beneficiary, nation_id)).fetchone()
    if not b:
        raise ValueError("The money must go to a citizen or a business of this country.")
    g, members = officials(c, nation_id)
    if beneficiary == g or beneficiary in [m["user_id"] for m in members]:
        raise ValueError("The governor and the council cannot receive money from a round they decide.")
    balance = core.balance(c, "nation", nation_id)
    pot = int(Decimal(balance) * POT_SHARE)
    if asked <= 0 or asked > pot:
        raise ValueError("Ask for an amount up to the round's budget: %s USDC." % core.usdc(pot))
    uid_ = c.execute("INSERT INTO round_uses(round_id, author_id, purpose, title, body, beneficiary_id, shop_id, asked) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                     (r["id"], uid, purpose, title, body, beneficiary, shop_id or None, asked)).fetchone()["id"]
    gov.note(c, nation_id, "budget", 'New proposal in budget round {round}: "{title}", {amount} USDC to {name}.', uid, {"round": r["id"], "title": title, "amount": core.usdc(asked), "name": b["display_name"]})
    return uid_


def support(c, use_id, uid, on=True):
    u = c.execute("SELECT x.*, r.nation_id, r.status FROM round_uses x JOIN budget_rounds r ON r.id=x.round_id WHERE x.id=%s FOR UPDATE", (use_id,)).fetchone()
    if not u or u["status"] != "proposals" or u["withdrawn"]:
        raise ValueError("Support is closed for this proposal.")
    if uid == u["author_id"] or _conflicted(c, u["nation_id"], uid, {u["beneficiary_id"]}):
        raise ValueError("You cannot support a proposal that pays you or your own network.")
    w = weight(c, uid, u["nation_id"])
    if w <= 0:
        raise ValueError(why_no_weight(c, uid, u["nation_id"]))
    if on:
        c.execute("INSERT INTO round_support(use_id, user_id, weight) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (use_id, uid, w))
    else:
        c.execute("DELETE FROM round_support WHERE use_id=%s AND user_id=%s", (use_id, uid))
    _recount(c, use_id)


def _recount(c, use_id):
    """Support counts once per network: when several supporters registered from the same network, only the strongest counts."""
    rows = c.execute("SELECT s.weight, COALESCE(NULLIF(u.reg_ip_hash,''), 'u' || u.id) AS net FROM round_support s JOIN users u ON u.id=s.user_id WHERE s.use_id=%s", (use_id,)).fetchall()
    best = {}
    for r in rows:
        best[r["net"]] = max(best.get(r["net"], Decimal(0)), Decimal(r["weight"]))
    c.execute("UPDATE round_uses SET support=%s, supporters=%s WHERE id=%s", (sum(best.values(), Decimal(0)), len(rows), use_id))


def withdraw(c, use_id, uid):
    if not c.execute("UPDATE round_uses x SET withdrawn=true FROM budget_rounds r WHERE x.id=%s AND x.author_id=%s AND r.id=x.round_id AND r.status='proposals' RETURNING x.id",
                     (use_id, uid)).fetchone():
        raise ValueError("Only the author can withdraw, and only while proposals are open.")


def finalists(c, rid):
    return c.execute("SELECT x.*, b.display_name AS beneficiary_name, b.handle AS beneficiary_handle, s.name AS shop_name, a.display_name AS author_name "
                     "FROM round_uses x JOIN users b ON b.id=x.beneficiary_id JOIN users a ON a.id=x.author_id LEFT JOIN shops s ON s.id=x.shop_id "
                     "WHERE x.round_id=%s AND x.finalist ORDER BY x.support DESC, x.id", (rid,)).fetchall()


def allocate(c, nation_id, uid, amounts):
    """The governor sets the amount of each finalist. Saving again clears earlier signatures."""
    r = live(c, nation_id, lock=True)
    g, _ = officials(c, nation_id)
    if not r or r["status"] != "allocation":
        raise ValueError("Amounts are set only in step 3 of a round.")
    if uid != g:
        raise ValueError("Only the governor sets the amounts.")
    fin = finalists(c, r["id"])
    total = 0
    for x in fin:
        a = max(0, int(amounts.get(x["id"], 0)))
        if a > int(x["asked"]):
            raise ValueError("An amount can't be more than the proposal asked for.")
        total += a
        c.execute("UPDATE round_uses SET allocated=%s WHERE id=%s", (a, x["id"]))
    if total > r["pot"]:
        raise ValueError("The amounts add up to more than the round's budget.")
    if total == 0:
        raise ValueError("Give at least one proposal an amount.")
    c.execute("DELETE FROM round_signs WHERE round_id=%s", (r["id"],))
    c.execute("INSERT INTO round_signs(round_id, user_id) VALUES (%s,%s)", (r["id"], uid))
    c.execute("UPDATE budget_rounds SET allocated_by=%s, allocated_at=now() WHERE id=%s", (uid, r["id"]))
    _maybe_to_vote(c, r["id"], nation_id)


def sign(c, nation_id, uid):
    r = live(c, nation_id, lock=True)
    g, members = officials(c, nation_id)
    if not r or r["status"] != "allocation" or not r["allocated_by"]:
        raise ValueError("There is no distribution to sign yet.")
    if uid not in [m["user_id"] for m in members]:
        raise ValueError("Only council members sign the distribution.")
    c.execute("INSERT INTO round_signs(round_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (r["id"], uid))
    _maybe_to_vote(c, r["id"], nation_id)


def _ready(c, rid, nation_id):
    """The amounts stand when the governor and a majority of the council have signed them (the governor alone when there is no council)."""
    g, members = officials(c, nation_id)
    signed = {x["user_id"] for x in c.execute("SELECT user_id FROM round_signs WHERE round_id=%s", (rid,)).fetchall()}
    council = {m["user_id"] for m in members}
    return bool(g) and g in signed and (not council or len(signed & council) * 2 > len(council))


def _maybe_to_vote(c, rid, nation_id):
    if _ready(c, rid, nation_id):
        _start_vote(c, rid, nation_id, False)


def _start_vote(c, rid, nation_id, auto):
    c.execute("UPDATE budget_rounds SET status='vote', auto_allocated=%s, phase_ends=%s WHERE id=%s", (auto, _now() + timedelta(days=DAYS["vote"]), rid))
    total = sum(int(x["allocated"]) for x in finalists(c, rid))
    gov.note(c, nation_id, "budget", "Budget round {round}: the distribution of {amount} USDC was set automatically by support. Citizens vote for {days} days." if auto
             else "Budget round {round}: the distribution of {amount} USDC was set by the governor and the council. Citizens vote for {days} days.", None,
             {"round": rid, "amount": core.usdc(total), "days": DAYS["vote"]})


def vote(c, nation_id, uid, yes):
    r = live(c, nation_id, lock=True)
    if not r or r["status"] != "vote":
        raise ValueError("There is no distribution to vote on now.")
    fin = finalists(c, r["id"])
    paid_to = {x["beneficiary_id"] for x in fin if x["allocated"] > 0}
    g, members = officials(c, nation_id)
    if uid == g or uid in [m["user_id"] for m in members]:
        raise ValueError("The governor and the council set the amounts; the vote belongs to the other citizens.")
    if _conflicted(c, nation_id, uid, paid_to):
        raise ValueError("You would receive money from this distribution, so you do not vote on it.")
    w = weight(c, uid, nation_id)
    if w <= 0:
        raise ValueError(why_no_weight(c, uid, nation_id))
    c.execute("INSERT INTO round_votes(round_id, user_id, yes, weight) VALUES (%s,%s,%s,%s) ON CONFLICT (round_id, user_id) DO UPDATE SET yes=EXCLUDED.yes, weight=EXCLUDED.weight, at=now()",
              (r["id"], uid, bool(yes), w))


def tally(c, rid):
    """Weighted yes and no, counting each network once (its strongest voter's vote)."""
    rows = c.execute("SELECT v.yes, v.weight, COALESCE(NULLIF(u.reg_ip_hash,''), 'u' || u.id) AS net FROM round_votes v JOIN users u ON u.id=v.user_id "
                     "WHERE v.round_id=%s ORDER BY v.weight DESC, v.at", (rid,)).fetchall()
    seen, yes, no = set(), Decimal(0), Decimal(0)
    for r in rows:
        if r["net"] in seen:
            continue
        seen.add(r["net"])
        if r["yes"]:
            yes += Decimal(r["weight"])
        else:
            no += Decimal(r["weight"])
    return yes, no, len(seen)


def settle_due(c, nation_id=None):
    """Move every round whose step has ended to the next step. Runs on page loads, like the other timed jobs."""
    rows = c.execute("SELECT * FROM budget_rounds WHERE status IN ('proposals','allocation','vote') AND phase_ends <= now() AND (%s::int IS NULL OR nation_id=%s) "
                     "ORDER BY id FOR UPDATE SKIP LOCKED", (nation_id, nation_id)).fetchall()
    for r in rows:
        nid = r["nation_id"]
        if r["status"] == "proposals":
            top = c.execute("SELECT id FROM round_uses WHERE round_id=%s AND NOT withdrawn AND support > 0 ORDER BY support DESC, id LIMIT %s", (r["id"], FINALISTS)).fetchall()
            if not top:
                c.execute("UPDATE budget_rounds SET status='lapsed', decided_at=now(), note='No proposal had support.' WHERE id=%s", (r["id"],))
                gov.note(c, nid, "budget", "Budget round {round} closed without a decision: no proposal had support. A new round is open.", None, {"round": r["id"]})
                ensure_round(c, nid)
                continue
            c.execute("UPDATE round_uses SET finalist=true WHERE id = ANY(%s)", ([x["id"] for x in top],))
            pot = int(Decimal(core.balance(c, "nation", nid)) * POT_SHARE)
            c.execute("UPDATE budget_rounds SET status='allocation', pot=%s, phase_ends=%s WHERE id=%s", (pot, _now() + timedelta(days=DAYS["allocation"]), r["id"]))
            gov.note(c, nid, "budget", "Budget round {round}: {count} proposals go forward. The governor and the council set the amounts within {amount} USDC.", None, {"round": r["id"], "count": len(top), "amount": core.usdc(pot)})
        elif r["status"] == "allocation":
            if r["allocated_by"] and _ready(c, r["id"], nid):
                _start_vote(c, r["id"], nid, False)
                continue
            fin = finalists(c, r["id"])                  # no decision in time: amounts in proportion to support, never above what was asked
            total = sum((Decimal(x["support"]) for x in fin), Decimal(0)) or Decimal(1)
            left = r["pot"]
            for x in fin:
                a = min(int(x["asked"]), int(Decimal(r["pot"]) * Decimal(x["support"]) / total), left)
                left -= a
                c.execute("UPDATE round_uses SET allocated=%s WHERE id=%s", (a, x["id"]))
            _start_vote(c, r["id"], nid, True)
        else:
            yes, no, voters = tally(c, r["id"])
            c.execute("UPDATE budget_rounds SET yes_w=%s, no_w=%s, voters=%s WHERE id=%s", (yes, no, voters, r["id"]))
            share = yes / (yes + no) if yes + no else Decimal(0)
            if voters < MIN_VOTERS:
                c.execute("UPDATE budget_rounds SET status='lapsed', decided_at=now(), note=%s WHERE id=%s", (f"Fewer than {MIN_VOTERS} citizens voted.", r["id"]))
                gov.note(c, nid, "budget", "Budget round {round} lapsed: fewer than {min} citizens voted. The money stays in the treasury.", None, {"round": r["id"], "min": MIN_VOTERS})
            elif share < PASS:
                c.execute("UPDATE budget_rounds SET status='refused', decided_at=now(), note=%s WHERE id=%s", (f"{share * 100:.0f}% yes.", r["id"]))
                gov.note(c, nid, "budget", "Budget round {round} was refused: {pct}% yes. The money stays in the treasury.", None, {"round": r["id"], "pct": f"{share * 100:.0f}"})
            else:
                paid = 0
                for x in finalists(c, r["id"]):
                    if x["allocated"] <= 0 or core.balance(c, "nation", nid) < x["allocated"]:
                        continue
                    core.transfer(c, "budget_paid", f"round:{r['id']}:{x['id']}", [(core.account(c, "nation", nid), core.account(c, "user", x["beneficiary_id"]), int(x["allocated"]))])
                    c.execute("UPDATE round_uses SET paid=true WHERE id=%s", (x["id"],))
                    paid += int(x["allocated"])
                c.execute("UPDATE budget_rounds SET status='paid', decided_at=now(), note=%s WHERE id=%s", (f"{share * 100:.0f}% yes.", r["id"]))
                gov.note(c, nid, "budget", "Budget round {round} passed with {pct}% yes: {amount} USDC paid from the treasury.", None, {"round": r["id"], "pct": f"{share * 100:.0f}", "amount": core.usdc(paid)})
            ensure_round(c, nid)                          # the next round opens at once
    return len(rows)


def view(c, nation_id, uid=None):
    settle_due(c, nation_id)
    r = ensure_round(c, nation_id)
    # completed orders paid their whole tax; others may already have paid the tax of released stages
    tax = c.execute("SELECT market, COALESCE(SUM(CASE WHEN status='completed' THEN nation_tax ELSE tax_released END),0) AS tax, COUNT(*) FILTER (WHERE status='completed') AS orders "
                    "FROM orders WHERE nation_id=%s AND currency='test' GROUP BY market", (nation_id,)).fetchall()      # the pilot treasury holds test USDC
    duty = int(c.execute("SELECT COALESCE(SUM(import_duty),0) AS n FROM orders WHERE buyer_nation_id=%s AND status='completed' AND currency='test'", (nation_id,)).fetchone()["n"])
    real = core.balance(c, "nation_usdc", nation_id)     # real USDC collected once it is switched on, kept apart from the pilot money
    by = {x["market"]: int(x["tax"]) for x in tax}
    uses = c.execute("SELECT x.*, b.display_name AS beneficiary_name, b.handle AS beneficiary_handle, s.name AS shop_name, a.display_name AS author_name, "
                     "EXISTS (SELECT 1 FROM round_support s2 WHERE s2.use_id=x.id AND s2.user_id=%s) AS mine "
                     "FROM round_uses x JOIN users b ON b.id=x.beneficiary_id JOIN users a ON a.id=x.author_id LEFT JOIN shops s ON s.id=x.shop_id "
                     "WHERE x.round_id=%s AND NOT x.withdrawn ORDER BY x.finalist DESC, x.support DESC, x.id", (uid or 0, r["id"])).fetchall()
    g, members = officials(c, nation_id)
    signed = {x["user_id"] for x in c.execute("SELECT user_id FROM round_signs WHERE round_id=%s", (r["id"],)).fetchall()}
    yes, no, voters = tally(c, r["id"])
    my = c.execute("SELECT yes FROM round_votes WHERE round_id=%s AND user_id=%s", (r["id"], uid or 0)).fetchone()
    history = c.execute("SELECT r.*, (SELECT COALESCE(SUM(allocated) FILTER (WHERE paid),0) FROM round_uses x WHERE x.round_id=r.id) AS paid_total "
                        "FROM budget_rounds r WHERE r.nation_id=%s AND r.status IN ('paid','refused','lapsed') ORDER BY r.id DESC LIMIT 20", (nation_id,)).fetchall()
    payments = c.execute("SELECT x.*, r.decided_at, b.display_name AS beneficiary_name, b.handle AS beneficiary_handle, s.name AS shop_name FROM round_uses x "
                         "JOIN budget_rounds r ON r.id=x.round_id JOIN users b ON b.id=x.beneficiary_id LEFT JOIN shops s ON s.id=x.shop_id "
                         "WHERE r.nation_id=%s AND x.paid ORDER BY r.decided_at DESC, x.id LIMIT 40", (nation_id,)).fetchall()
    old = c.execute("SELECT b.amount, b.category, b.decided_at, u.display_name FROM budget_items b JOIN users u ON u.id=b.recipient_id "
                    "WHERE b.nation_id=%s AND b.status='paid' ORDER BY b.id DESC LIMIT 20", (nation_id,)).fetchall()
    moves = c.execute("SELECT e.amount, t.kind, t.ref, t.created_at FROM entries e JOIN txs t ON t.id=e.tx_id JOIN accounts a ON a.id=e.account_id "
                      "WHERE a.kind='nation' AND a.owner_id=%s ORDER BY e.id DESC LIMIT 25", (nation_id,)).fetchall()
    balance = core.balance(c, "nation", nation_id)
    me = {}
    if uid:
        me = {"weight": weight(c, uid, nation_id), "why": why_no_weight(c, uid, nation_id), "governor": uid == g,
              "adviser": uid in [m["user_id"] for m in members], "signed": uid in signed, "vote": my["yes"] if my else None,
              "can_propose": social.standing(c, uid)["score"] >= MIN_PROPOSER_SCORE and weight(c, uid, nation_id) > 0,
              "has_proposal": any(x["author_id"] == uid for x in uses)}
    step = {"proposals": 0, "allocation": 2, "vote": 3}[r["status"]]
    return {"balance": balance, "real": real, "tax": by, "duty": duty, "collected": sum(by.values()) + duty, "round": r, "step": step, "uses": uses,
            "finalists": [x for x in uses if x["finalist"]], "pot": r["pot"] or int(Decimal(balance) * POT_SHARE),
            "allocated": sum(int(x["allocated"]) for x in uses if x["finalist"]), "governor_id": g, "council": members, "signed": signed,
            "yes": yes, "no": no, "voters": voters, "share": (yes / (yes + no) * 100) if yes + no else None, "me": me,
            "history": history, "payments": payments, "old": old, "moves": moves,
            "paid": sum(int(x["allocated"]) for x in payments) + sum(int(x["amount"]) for x in old)}
