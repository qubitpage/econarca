"""Resolution centre for orders that went wrong.

Modelled on how large marketplaces settle problems (eBay Money Back Guarantee, Fiverr Resolution Center) and on EU rules for
online marketplaces (Digital Services Act Arts. 20, 21, 30). Econarca is an intermediary: the contract is between buyer and seller.

1. Opening: the buyer opens a case with its kind, what was agreed, what was asked later and what went wrong, and attaches evidence.
   The offer as it was when the order was paid is kept on the case file. The money stays in escrow.
2. Talk (3 days): the seller answers - full refund, partial refund, a fix by a date, or a reasoned refusal with evidence.
   If the seller does not answer in time, the buyer gets the money back automatically.
3. Panel: if the two sides do not agree, either one may ask for a decision. Three reviewers decide - not drawn by lot, but chosen
   among citizens with a long, clean record: account old enough, many completed orders, no lost cases, who read the reviewer guide,
   with no link to either side, preferring experience in the same market. Majority decides: refund, pay the seller, or split.
4. Appeal (2 days) and staff: a decision waits two days. Either side may appeal with new evidence; then, and for high-value orders,
   or when there are not enough qualified reviewers, Econarca staff decide. Staff decisions are final on the platform; the courts
   and consumer bodies of each country remain open to both sides."""
from datetime import datetime, timedelta, timezone

from . import core, gov

JURY = 3
TALK_DAYS, PANEL_DAYS, APPEAL_DAYS = 3, 3, 2
MIN_DAYS, MIN_ORDERS = 90, 10                     # who may review: account age and completed orders
STAFF_FROM = 500 * core.UNIT                       # orders from this price are always decided by staff
KINDS = {"not_received": "Not delivered", "not_as_described": "Not as described", "incomplete": "Work not finished",
         "quality": "Poor quality", "other": "Something else"}
DECISIONS = {"refund": "Return the money to the buyer", "release": "Pay the seller", "split": "Split the money in half"}


def _now():
    return datetime.now(timezone.utc)


def event(c, oid, uid, role, kind, body="", amount=None, files=None):
    c.execute("INSERT INTO case_events(order_id, author_id, role, kind, body, amount, files) VALUES (%s,%s,%s,%s,%s,%s,%s)",
              (oid, uid, role, kind, (body or "").strip()[:3000], amount, core.Jsonb(files or [])))


def snapshot(c, o):
    """What the seller offered, as it stood when the case opened (the listing may change later)."""
    l = c.execute("SELECT title, description, price, market, category, city, attrs, stages FROM listings WHERE id=%s", (o["listing_id"],)).fetchone()
    return {"title": o["title"], "price": o["price"], "market": o["market"], "description": (l or {}).get("description", ""),
            "city": (l or {}).get("city", ""), "attrs": (l or {}).get("attrs") or {}, "stages": o.get("stages") or []}


def open_case(c, oid, buyer_id, kind, agreed, asked, wrong, files=None):
    kind = kind if kind in KINDS else "other"
    wrong = (wrong or "").strip()
    if len(wrong) < 10:
        raise ValueError("Say what went wrong, in a sentence or two.")
    core.dispute(c, oid, buyer_id, wrong)
    o = c.execute("SELECT * FROM orders WHERE id=%s", (oid,)).fetchone()
    c.execute("UPDATE orders SET dispute_kind=%s, dispute_stage='talk', dispute_deadline=%s, dispute_opened=now(), offer_snapshot=%s, "
              "dispute_agreed=%s, dispute_asked=%s WHERE id=%s",
              (kind, _now() + timedelta(days=TALK_DAYS), core.Jsonb(snapshot(c, o)), (agreed or "").strip()[:2000], (asked or "").strip()[:2000], oid))
    event(c, oid, buyer_id, "buyer", "opened", wrong, files=files)


def _case(c, oid, lock=True):
    o = c.execute("SELECT * FROM orders WHERE id=%s AND status='disputed'" + (" FOR UPDATE" if lock else ""), (oid,)).fetchone()
    if not o:
        raise ValueError("This case is already closed.")
    return o


def _role(o, uid):
    return "buyer" if uid == o["buyer_id"] else "seller" if uid == o["seller_id"] else None


def add_evidence(c, oid, uid, body, files=None):
    o = _case(c, oid)
    role = _role(o, uid)
    if not role:
        raise ValueError("Only the buyer and the seller can add to the case file.")
    if not (body or "").strip() and not files:
        raise ValueError("Write something or add a photo.")
    event(c, oid, uid, role, "evidence", body, files=files)


def seller_answer(c, oid, uid, choice, body="", amount=0, files=None):
    o = _case(c, oid)
    if uid != o["seller_id"]:
        raise ValueError("Only the seller can answer this case.")
    if o["dispute_stage"] != "talk":
        raise ValueError("The case is already with the reviewers.")
    if choice == "refund":
        event(c, oid, uid, "seller", "refund", body)
        finish(c, o, "refund", "The seller returned the money.")
    elif choice == "partial":
        left = o["price"] - o["released"]
        if not 0 < amount < left:
            raise ValueError("Offer a part of the price: more than nothing and less than the whole.")
        event(c, oid, uid, "seller", "offer_partial", body, amount, files)
    elif choice == "fix":
        if len((body or "").strip()) < 10:
            raise ValueError("Say what you will fix and by when.")
        event(c, oid, uid, "seller", "offer_fix", body, files=files)
    elif choice == "reject":
        if len((body or "").strip()) < 10:
            raise ValueError("Explain your side in a sentence or two.")
        event(c, oid, uid, "seller", "reject", body, files=files)
    else:
        raise ValueError("Unknown action.")
    c.execute("UPDATE orders SET dispute_reply=%s, updated_at=now() WHERE id=%s", ((body or "")[:1000], oid))


def last_offer(c, oid):
    return c.execute("SELECT * FROM case_events WHERE order_id=%s AND kind IN ('offer_partial','offer_fix','accept','decline') ORDER BY id DESC LIMIT 1",
                     (oid,)).fetchone()


def buyer_reply(c, oid, uid, accept):
    o = _case(c, oid)
    if uid != o["buyer_id"]:
        raise ValueError("Only the buyer can answer the seller's offer.")
    off = last_offer(c, oid)
    if not off or off["kind"] not in ("offer_partial", "offer_fix"):
        raise ValueError("There is no offer waiting for an answer.")
    event(c, oid, uid, "buyer", "accept" if accept else "decline")
    if not accept:
        return
    if off["kind"] == "offer_partial":
        split(c, o, off["amount"])
        close(c, o, None, "The buyer accepted a partial refund.")
    else:                                          # a fix: the order goes back to work; the buyer can open a new case later
        c.execute("UPDATE orders SET status='paid', dispute_stage='closed', updated_at=now() WHERE id=%s", (oid,))
        event(c, oid, None, "system", "closed", "The buyer accepted the seller's fix. The order is open again.")


def split(c, o, refund_amt):
    """Settle the money still in escrow in two parts: refund_amt back to the buyer, the rest to the seller with its share of fees and tax."""
    esc = core.acct(c, o.get("currency"), "escrow")
    left = o["price"] - o["released"]
    s = left - refund_amt
    fee, tax = (o["platform_fee"] - o["fee_released"]) * s // left, (o["nation_tax"] - o["tax_released"]) * s // left
    duty_b = o["import_duty"] * refund_amt // left
    legs = [(esc, core.acct(c, o.get("currency"), "user", o["seller_id"]), s - fee - tax), (esc, core.acct(c, o.get("currency"), "platform"), fee),
            (esc, core.acct(c, o.get("currency"), "nation", o["nation_id"]), tax), (esc, core.acct(c, o.get("currency"), "user", o["buyer_id"]), refund_amt + duty_b)]
    if o["import_duty"] - duty_b:
        legs.append((esc, core.acct(c, o.get("currency"), "nation", o["buyer_nation_id"]), o["import_duty"] - duty_b))
    core.transfer(c, "order_split", f"order:{o['id']}", [x for x in legs if x[2] > 0])
    c.execute("UPDATE orders SET status='completed', returned=%s, price=released+%s, platform_fee=fee_released+%s, nation_tax=tax_released+%s, "
              "import_duty=%s, updated_at=now() WHERE id=%s", (refund_amt + duty_b, s, fee, tax, o["import_duty"] - duty_b, o["id"]))


def close(c, o, loser, note):
    c.execute("UPDATE orders SET dispute_stage='closed', dispute_loser=%s WHERE id=%s", (loser, o["id"]))
    event(c, o["id"], None, "system", "closed", note)


def finish(c, o, decision, note):
    """Move the money as decided and close the case."""
    if decision == "split":
        split(c, o, (o["price"] - o["released"]) // 2)
        loser = None
    else:
        core.settle(c, o["id"], decision == "release")
        loser = o["seller_id"] if decision == "refund" else o["buyer_id"]
    close(c, o, loser, note)
    gov.note(c, o["nation_id"], "court", {"refund": "Case {case} closed: money returned to the buyer.", "release": "Case {case} closed: seller paid.",
                                          "split": "Case {case} closed: money split between buyer and seller."}[decision], None, {"case": f"{o['id']:06d}"})


# ---- reviewers
def qualified(c, o, n=JURY):
    """Reviewers for a case, best first: clean record, experience in the same market, the fewest cases lately. Never random."""
    return c.execute(
        "WITH done AS (SELECT u.id, COUNT(x.id) AS orders, COUNT(x.id) FILTER (WHERE x.market=%(m)s) AS same "
        "  FROM users u JOIN orders x ON (x.buyer_id=u.id OR x.seller_id=u.id) AND x.status='completed' GROUP BY u.id) "
        "SELECT u.id, COALESCE(d.orders, 0) AS orders, COALESCE(d.same, 0) AS same FROM users u LEFT JOIN done d ON d.id=u.id "
        "WHERE u.reviewer_since IS NOT NULL AND NOT u.is_demo AND NOT u.suspended AND NOT u.deleted AND u.created_at < now() - make_interval(days => %(age)s) "
        "AND COALESCE(d.orders, 0) >= %(min)s AND u.id NOT IN (%(b)s, %(s)s) "
        "AND u.id NOT IN (SELECT user_id FROM jurors WHERE order_id=%(o)s UNION SELECT user_id FROM jurors_out WHERE order_id=%(o)s) "
        "AND NOT EXISTS (SELECT 1 FROM orders y WHERE y.dispute_loser=u.id AND y.updated_at > now() - interval '365 days') "
        "AND NOT EXISTS (SELECT 1 FROM orders y WHERE (y.buyer_id=u.id AND y.seller_id IN (%(b)s,%(s)s)) OR (y.seller_id=u.id AND y.buyer_id IN (%(b)s,%(s)s))) "
        "AND (u.reg_ip_hash='' OR u.reg_ip_hash NOT IN (SELECT reg_ip_hash FROM users WHERE id IN (%(b)s,%(s)s) AND reg_ip_hash<>'')) "
        "ORDER BY COALESCE(d.same, 0) DESC, (SELECT COUNT(*) FROM jurors j WHERE j.user_id=u.id AND j.drawn_at > now() - interval '30 days'), COALESCE(d.orders, 0) DESC, u.id LIMIT %(n)s",
        {"o": o["id"], "m": o["market"], "age": MIN_DAYS, "min": MIN_ORDERS, "b": o["buyer_id"], "s": o["seller_id"], "n": n}).fetchall()


def eligible(c, uid):
    """Why a citizen can or cannot review cases yet."""
    u = c.execute("SELECT u.*, (SELECT COUNT(*) FROM orders x WHERE (x.buyer_id=u.id OR x.seller_id=u.id) AND x.status='completed') AS done, "
                  "(SELECT COUNT(*) FROM orders y WHERE y.dispute_loser=u.id AND y.updated_at > now() - interval '365 days') AS lost FROM users u WHERE u.id=%s",
                  (uid,)).fetchone()
    days = (_now() - u["created_at"]).days
    return {"days": days, "orders": u["done"], "lost": u["lost"], "joined": u["reviewer_since"],
            "ok": days >= MIN_DAYS and u["done"] >= MIN_ORDERS and not u["lost"] and not u["is_demo"]}


def join_reviewers(c, uid, read_guide):
    if not read_guide:
        raise ValueError("Read the reviewer guide and tick the box first.")
    if not eligible(c, uid)["ok"]:
        raise ValueError("You cannot review cases yet: see what is still missing.")
    c.execute("UPDATE users SET reviewer_since=COALESCE(reviewer_since, now()) WHERE id=%s", (uid,))


def leave_reviewers(c, uid):
    c.execute("UPDATE users SET reviewer_since=NULL WHERE id=%s", (uid,))


def escalate(c, oid, uid):
    o = _case(c, oid)
    if not _role(o, uid):
        raise ValueError("Only the buyer and the seller can ask for a decision.")
    if o["dispute_stage"] != "talk":
        raise ValueError("The case is already with the reviewers.")
    answered = c.execute("SELECT 1 FROM case_events WHERE order_id=%s AND role='seller' AND kind IN ('reject','offer_partial','offer_fix')", (oid,)).fetchone()
    if not answered and o["dispute_deadline"] > _now():
        raise ValueError("The seller has three days to answer before a decision can be asked for.")
    event(c, oid, uid, _role(o, uid), "escalate")
    to_panel(c, o)


def to_panel(c, o):
    if o["price"] >= STAFF_FROM:
        return to_staff(c, o, "High-value order: Econarca staff decide.")
    pool = qualified(c, o)
    if len(pool) < JURY:
        return to_staff(c, o, "Not enough qualified reviewers yet: Econarca staff decide.")
    for r in pool:
        c.execute("INSERT INTO jurors(order_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (o["id"], r["id"]))
    c.execute("UPDATE orders SET dispute_stage='panel', dispute_deadline=%s WHERE id=%s", (_now() + timedelta(days=PANEL_DAYS), o["id"]))
    event(c, o["id"], None, "system", "panel", "Three qualified reviewers are studying the case.")


def to_staff(c, o, why):
    c.execute("UPDATE orders SET dispute_stage='staff', dispute_deadline=NULL WHERE id=%s", (o["id"],))
    event(c, o["id"], None, "system", "staff", why)


def draw(c, oid):
    """Kept for older callers: a case goes to reviewers only through escalate()."""
    return 0


def vote(c, oid, uid, choice, reason):
    reason = (reason or "").strip()[:1500]
    if choice not in DECISIONS:
        raise ValueError("Choose one of the decisions.")
    if len(reason) < 10:
        raise ValueError("Give your reason in a sentence or two.")
    o = _case(c, oid)
    if o["dispute_stage"] != "panel":
        raise ValueError("This case is not waiting for reviewers.")
    if not c.execute("UPDATE jurors SET vote=%s, reason=%s, voted_at=now() WHERE order_id=%s AND user_id=%s AND vote IS NULL RETURNING user_id",
                     (choice, reason, oid, uid)).fetchone():
        raise ValueError("You are not a reviewer of this case, or you already voted.")
    t = {r["vote"]: r["n"] for r in c.execute("SELECT vote, COUNT(*) AS n FROM jurors WHERE order_id=%s AND vote IS NOT NULL GROUP BY vote", (oid,)).fetchall()}
    win = next((k for k, v in t.items() if v >= JURY // 2 + 1), None)
    if win:
        c.execute("UPDATE orders SET dispute_stage='proposed', dispute_decision=%s, dispute_deadline=%s WHERE id=%s",
                  (win, _now() + timedelta(days=APPEAL_DAYS), oid))
        event(c, oid, None, "system", "decided", DECISIONS[win])
        return "decided"
    if sum(t.values()) >= JURY:                    # three different answers
        to_staff(c, o, "The reviewers did not agree: Econarca staff decide.")
    return "recorded"


def appeal(c, oid, uid, body, files=None):
    o = _case(c, oid)
    if not _role(o, uid):
        raise ValueError("Only the buyer and the seller can appeal.")
    if o["dispute_stage"] != "proposed":
        raise ValueError("There is no decision to appeal.")
    if len((body or "").strip()) < 20:
        raise ValueError("An appeal needs new facts: explain them in a few sentences.")
    event(c, oid, uid, _role(o, uid), "appeal", body, files=files)
    to_staff(c, o, "Appeal: Econarca staff review the case with the new evidence.")


def staff_decide(c, oid, decision, note):
    o = _case(c, oid)
    if decision not in DECISIONS:
        raise ValueError("Choose one of the decisions.")
    event(c, oid, None, "staff", "staff_decision", note or DECISIONS[decision])
    finish(c, o, decision, "Decided by Econarca staff: " + DECISIONS[decision].lower() + ".")


def sweep(c):
    """Apply what the clock decides: no answer from the seller means a refund; a decision not appealed in time takes effect;
    reviewers who do not finish in time hand the case to staff. Runs on page loads, so no background job is needed."""
    for o in c.execute("SELECT * FROM orders WHERE status='disputed' AND dispute_deadline < now() AND dispute_stage IN ('talk','proposed','panel') "
                       "ORDER BY id LIMIT 50 FOR UPDATE SKIP LOCKED").fetchall():
        if o["dispute_stage"] == "talk":
            if not c.execute("SELECT 1 FROM case_events WHERE order_id=%s AND role='seller'", (o["id"],)).fetchone():
                event(c, o["id"], None, "system", "auto", "The seller did not answer in three days: the money goes back to the buyer.")
                finish(c, o, "refund", "Refunded automatically.")
        elif o["dispute_stage"] == "proposed":
            finish(c, o, o["dispute_decision"], "The reviewers' decision took effect: " + DECISIONS[o["dispute_decision"]].lower() + ".")
        elif not replace_idle(c, o):
            to_staff(c, o, "The reviewers did not finish in time: Econarca staff decide.")


def replace_idle(c, o):
    """Once per case, reviewers who have not voted by the deadline are replaced by the next qualified reviewers and the panel
    gets a new deadline. A second delay, or too few replacements, hands the case to staff. Returns True when replaced."""
    if c.execute("SELECT 1 FROM jurors_out WHERE order_id=%s", (o["id"],)).fetchone():
        return False
    idle = [r["user_id"] for r in c.execute("SELECT user_id FROM jurors WHERE order_id=%s AND vote IS NULL", (o["id"],)).fetchall()]
    fresh = qualified(c, o, len(idle)) if idle else []
    if not idle or len(fresh) < len(idle):
        return False
    for uid in idle:
        c.execute("INSERT INTO jurors_out(order_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (o["id"], uid))
        c.execute("DELETE FROM jurors WHERE order_id=%s AND user_id=%s", (o["id"], uid))
    for r in fresh:
        c.execute("INSERT INTO jurors(order_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (o["id"], r["id"]))
    c.execute("UPDATE orders SET dispute_deadline=%s WHERE id=%s", (_now() + timedelta(days=PANEL_DAYS), o["id"]))
    event(c, o["id"], None, "system", "replaced", "A reviewer who did not vote in time was replaced; the panel has a new deadline.")
    return True


def file(c, oid):
    o = c.execute("SELECT o.*, b.display_name AS buyer_name, s.display_name AS seller_name FROM orders o JOIN users b ON b.id=o.buyer_id "
                  "JOIN users s ON s.id=o.seller_id WHERE o.id=%s", (oid,)).fetchone()
    ev = c.execute("SELECT e.*, u.display_name FROM case_events e LEFT JOIN users u ON u.id=e.author_id WHERE e.order_id=%s ORDER BY e.id", (oid,)).fetchall()
    jury = c.execute("SELECT user_id, vote, reason, voted_at FROM jurors WHERE order_id=%s ORDER BY drawn_at", (oid,)).fetchall()
    return o, ev, jury


def docket(c, uid):
    """Cases waiting for this reviewer, and the cases this citizen is a party to."""
    sweep(c)
    cols = ("SELECT o.id, o.title, o.price, o.market, o.status, o.dispute_stage, o.dispute_kind, o.dispute_reason, o.dispute_reply, o.created_at, o.updated_at, "
            "o.buyer_id, o.seller_id, (SELECT COUNT(*) FROM jurors j WHERE j.order_id=o.id) AS jury, "
            "(SELECT COUNT(*) FROM jurors j WHERE j.order_id=o.id AND j.vote IS NOT NULL) AS voted FROM orders o ")
    mine = c.execute(cols + "JOIN jurors j ON j.order_id=o.id AND j.user_id=%s AND j.vote IS NULL WHERE o.status='disputed' AND o.dispute_stage='panel' "
                     "ORDER BY o.updated_at", (uid,)).fetchall()
    party = c.execute(cols + "WHERE o.status='disputed' AND (o.buyer_id=%s OR o.seller_id=%s) ORDER BY o.updated_at", (uid, uid)).fetchall()
    served = c.execute("SELECT COUNT(*) AS n FROM jurors WHERE user_id=%s AND vote IS NOT NULL", (uid,)).fetchone()["n"]
    return mine, party, served


def figures(c):
    return c.execute("SELECT (SELECT COUNT(*) FROM orders WHERE status='disputed') AS open, "
                     "(SELECT COUNT(*) FROM orders WHERE dispute_stage='closed') AS closed, "
                     "(SELECT COUNT(*) FROM case_events WHERE kind IN ('refund','accept') AND role IN ('seller','buyer')) AS agreed, "
                     "(SELECT COUNT(*) FROM users WHERE reviewer_since IS NOT NULL) AS reviewers").fetchone()