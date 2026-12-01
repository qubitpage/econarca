"""Citizens together: shops, thumbs, reviews after a completed order, the messenger with contact requests, standing and public ranks."""
import re

from psycopg.types.json import Jsonb

SOCIALS = {"website": "Website", "linkedin": "LinkedIn", "facebook": "Facebook", "instagram": "Instagram", "x": "X", "youtube": "YouTube",
           "tiktok": "TikTok", "github": "GitHub"}
SHOP_KINDS = {"products": "Products", "services": "Services", "both": "Products and services", "food": "Food and local produce"}
RANKS = [(400, "Pillar of the nation"), (150, "Master"), (60, "Trusted citizen"), (20, "Resident"), (0, "Newcomer")]


def clean_socials(form):
    out = {}
    for key in SOCIALS:
        v = (form.get("s_" + key) or "").strip()[:200]
        if re.match(r"(?!https?://)[a-z][a-z0-9+.\-]*:", v, re.I):
            continue                                   # only web links: no javascript:, data: or other schemes
        if v and not re.match(r"https?://", v, re.I):
            v = "https://" + v
        if v and re.fullmatch(r"https?://[^\s<>\"']{4,200}", v):
            out[key] = v
    return Jsonb(out)


# ---- shops
def save_shop(c, uid, name, kind, about, photo=None, trade="", services="", indexable=True, slug=""):
    name = name.strip()[:80]
    if len(name) < 2:
        raise ValueError("Give your business a name.")
    kind = kind if kind in SHOP_KINDS else "products"
    s = c.execute("INSERT INTO shops(owner_id, name, kind, about) VALUES (%s,%s,%s,%s) ON CONFLICT (owner_id) DO UPDATE "
                  "SET name=EXCLUDED.name, kind=EXCLUDED.kind, about=EXCLUDED.about RETURNING id", (uid, name, kind, about.strip()[:2000])).fetchone()
    c.execute("UPDATE shops SET trade=%s, services=%s, indexable=%s WHERE id=%s", (trade, " ".join(services.split())[:300], bool(indexable), s["id"]))
    from . import core
    cur = c.execute("SELECT s.slug, u.nation_id FROM shops s JOIN users u ON u.id=s.owner_id WHERE s.id=%s", (s["id"],)).fetchone()
    if slug.strip() and slug.strip().lower() != (cur["slug"] or ""):
        core.set_slug(c, s["id"], uid, slug)
    elif not cur["slug"]:
        c.execute("UPDATE shops SET slug=%s WHERE id=%s", (core.free_slug(c, name, cur["nation_id"], s["id"]), s["id"]))
    if photo:
        c.execute("UPDATE shops SET photo=%s WHERE id=%s", (photo, s["id"]))
    c.execute("UPDATE listings SET shop_id=%s WHERE seller_id=%s AND shop_id IS NULL", (s["id"], uid))
    return s["id"]


# ---- thumbs and reviews
def like(c, uid, listing_id, value):
    l = c.execute("SELECT seller_id FROM listings WHERE id=%s", (listing_id,)).fetchone()
    if not l:
        raise ValueError("Listing not found")
    if l["seller_id"] == uid:
        raise ValueError("You cannot rate your own listing.")
    if value == 0:
        c.execute("DELETE FROM likes WHERE listing_id=%s AND user_id=%s", (listing_id, uid))
    else:
        c.execute("INSERT INTO likes(listing_id, user_id, value) VALUES (%s,%s,%s) ON CONFLICT (listing_id, user_id) DO UPDATE SET value=EXCLUDED.value",
                  (listing_id, uid, 1 if value > 0 else -1))


def review(c, uid, order_id, rating, body):
    """Only the buyer of a completed order can review it, once. That keeps every review tied to a real purchase."""
    o = c.execute("SELECT * FROM orders WHERE id=%s AND buyer_id=%s AND status='completed'", (order_id, uid)).fetchone()
    if not o:
        raise ValueError("You can review an order after you confirmed it.")
    if not 1 <= rating <= 5:
        raise ValueError("Choose between 1 and 5 stars.")
    if c.execute("SELECT 1 FROM reviews WHERE order_id=%s", (order_id,)).fetchone():
        raise ValueError("This order already has your review.")
    c.execute("INSERT INTO reviews(order_id, listing_id, author_id, seller_id, rating, body) VALUES (%s,%s,%s,%s,%s,%s)",
              (order_id, o["listing_id"], uid, o["seller_id"], rating, body.strip()[:1000]))


# ---- messenger
def pair(a, b):
    return (a, b) if a < b else (b, a)


def send(c, me, other, body, listing_id=None):
    body = body.strip()[:2000]
    if not body:
        raise ValueError("Write a message first.")
    if me == other:
        raise ValueError("You cannot write to yourself.")
    u = c.execute("SELECT is_demo FROM users WHERE id=%s", (other,)).fetchone()
    if not u:
        raise ValueError("Citizen not found.")
    if u["is_demo"]:
        raise ValueError("This is a demo citizen and cannot answer messages.")
    lo, hi = pair(me, other)
    k = c.execute("SELECT * FROM contacts WHERE lo=%s AND hi=%s FOR UPDATE", (lo, hi)).fetchone()
    if not k:
        c.execute("INSERT INTO contacts(lo, hi, requested_by, listing_id) VALUES (%s,%s,%s,%s)", (lo, hi, me, listing_id))
    elif k["status"] == "blocked":
        raise ValueError("This conversation is closed.")
    elif k["status"] == "pending":
        if k["requested_by"] == me:
            raise ValueError("Your request is waiting. You can write again once it is accepted.")
        c.execute("UPDATE contacts SET status='accepted' WHERE lo=%s AND hi=%s", (lo, hi))     # answering a request accepts it
    c.execute("INSERT INTO messages(lo, hi, sender_id, body) VALUES (%s,%s,%s,%s)", (lo, hi, me, body))


def answer(c, me, other, accept):
    lo, hi = pair(me, other)
    c.execute("UPDATE contacts SET status=%s, blocked_by=%s WHERE lo=%s AND hi=%s AND status='pending' AND requested_by<>%s",
              ("accepted" if accept else "blocked", None if accept else me, lo, hi, me))


def block(c, me, other):
    """Close a conversation from one side; the other citizen can no longer write. Works before any message too."""
    if me == other or not c.execute("SELECT 1 FROM users WHERE id=%s", (other,)).fetchone():
        raise ValueError("Citizen not found.")
    lo, hi = pair(me, other)
    c.execute("INSERT INTO contacts(lo, hi, requested_by, status, blocked_by) VALUES (%s,%s,%s,'blocked',%s) "
              "ON CONFLICT (lo, hi) DO UPDATE SET status='blocked', blocked_by=EXCLUDED.blocked_by", (lo, hi, me, me))


def unblock(c, me, other):
    lo, hi = pair(me, other)
    if not c.execute("UPDATE contacts SET status='accepted', blocked_by=NULL WHERE lo=%s AND hi=%s AND status='blocked' AND blocked_by=%s RETURNING lo",
                     (lo, hi, me)).fetchone():
        raise ValueError("Only the citizen who closed the conversation can open it again.")


def blocked(c, me):
    return c.execute("SELECT u.id, u.display_name, u.photo, u.handle FROM contacts k JOIN users u ON u.id = CASE WHEN k.lo=%(me)s THEN k.hi ELSE k.lo END "
                     "WHERE (k.lo=%(me)s OR k.hi=%(me)s) AND k.status='blocked' AND k.blocked_by=%(me)s ORDER BY u.display_name", {"me": me}).fetchall()


def _own(c, me, mid):
    m = c.execute("SELECT * FROM messages WHERE id=%s FOR UPDATE", (mid,)).fetchone()
    if not m or m["sender_id"] != me:
        raise ValueError("Only the sender can change a message.")
    if m["deleted"]:
        raise ValueError("This message was deleted.")
    return m


def edit_message(c, me, mid, body):
    m = _own(c, me, mid)
    body = (body or "").strip()[:2000]
    if not body:
        raise ValueError("Write a message first.")
    if body != m["body"]:
        c.execute("UPDATE messages SET body=%s, edited_at=now() WHERE id=%s", (body, mid))
    return m["lo"] if m["hi"] == me else m["hi"]


def delete_message(c, me, mid):
    m = _own(c, me, mid)
    c.execute("UPDATE messages SET body='', deleted=true WHERE id=%s", (mid,))
    return m["lo"] if m["hi"] == me else m["hi"]


def inbox(c, me):
    return c.execute(
        "SELECT k.*, u.id AS other_id, u.display_name, u.photo, u.is_demo, m.body AS last_body, m.created_at AS last_at, m.sender_id AS last_sender, "
        "(SELECT COUNT(*) FROM messages x WHERE x.lo=k.lo AND x.hi=k.hi AND x.sender_id<>%(me)s AND NOT x.seen) AS unread "
        "FROM contacts k JOIN users u ON u.id = CASE WHEN k.lo=%(me)s THEN k.hi ELSE k.lo END "
        "LEFT JOIN LATERAL (SELECT * FROM messages m WHERE m.lo=k.lo AND m.hi=k.hi ORDER BY m.id DESC LIMIT 1) m ON true "
        "WHERE (k.lo=%(me)s OR k.hi=%(me)s) AND NOT (k.status='blocked' AND k.blocked_by=%(me)s) ORDER BY m.id DESC NULLS LAST", {"me": me}).fetchall()


def unread(c, me):
    return c.execute("SELECT COUNT(*) AS n FROM messages m JOIN contacts k ON k.lo=m.lo AND k.hi=m.hi WHERE (m.lo=%(me)s OR m.hi=%(me)s) "
                     "AND m.sender_id<>%(me)s AND NOT m.seen AND k.status<>'blocked'", {"me": me}).fetchone()["n"]


def thread(c, me, other, after=0):
    lo, hi = pair(me, other)
    k = c.execute("SELECT * FROM contacts WHERE lo=%s AND hi=%s", (lo, hi)).fetchone()
    rows = c.execute("SELECT * FROM messages WHERE lo=%s AND hi=%s AND id>%s ORDER BY id DESC LIMIT 200", (lo, hi, after)).fetchall()[::-1]
    c.execute("UPDATE messages SET seen=true WHERE lo=%s AND hi=%s AND sender_id<>%s AND NOT seen", (lo, hi, me))
    return k, rows


# ---- standing and ranks
SCORE_SQL = ("(SELECT COUNT(DISTINCT o.buyer_id) FROM orders o WHERE o.seller_id=u.id AND o.status='completed') * 10 "    # each different buyer once:
             "+ (SELECT COUNT(DISTINCT o.seller_id) FROM orders o WHERE o.buyer_id=u.id AND o.status='completed') * 3 "  # trading in a circle earns nothing more
             "+ (SELECT COUNT(*) FROM qualifications q WHERE q.user_id=u.id AND q.status='checked') * 15 "
             "+ (SELECT COUNT(*) FROM votes v WHERE v.voter_id=u.id) * 2 "
             "+ (SELECT COUNT(*) FROM elections e WHERE e.winner_id=u.id) * 25 "
             "+ (SELECT COALESCE(SUM((r.rating - 3) * 4), 0) FROM reviews r WHERE r.seller_id=u.id) "
             "+ (SELECT COUNT(*) FROM jurors j WHERE j.user_id=u.id AND j.vote IS NOT NULL) * 5 "
             "- (SELECT COUNT(*) FROM orders o WHERE o.seller_id=u.id AND o.status='refunded') * 8")


def rank_name(score):
    return next(name for floor, name in RANKS if score >= floor)


def standing(c, uid):
    r = c.execute("SELECT GREATEST(0, " + SCORE_SQL + ") AS score, "
                  "(SELECT COALESCE(SUM(o.nation_tax),0) FROM orders o WHERE o.seller_id=u.id AND o.status='completed') AS tax, "
                  "(SELECT COUNT(*) FROM reviews r WHERE r.seller_id=u.id) AS reviews, "
                  "(SELECT COALESCE(AVG(r.rating),0) FROM reviews r WHERE r.seller_id=u.id) AS rating FROM users u WHERE u.id=%s", (uid,)).fetchone()
    return {**r, "rank": rank_name(r["score"]), "rating": float(r["rating"])}


def ranks(c, nation_id=None):
    where, args = ("WHERE u.nation_id=%s", (nation_id,)) if nation_id else ("", ())
    base = ("SELECT u.id, u.display_name, u.photo, u.is_demo, u.city, n.name AS nation_name, n.code AS nation_code, GREATEST(0, " + SCORE_SQL + ") AS score, "
            "(SELECT COALESCE(SUM(o.nation_tax),0) FROM orders o WHERE o.seller_id=u.id AND o.status='completed') AS tax "
            "FROM users u JOIN nations n ON n.id=u.nation_id " + where)
    top = c.execute("SELECT * FROM (" + base + ") x WHERE score > 0 ORDER BY score DESC, id LIMIT 25", args).fetchall()
    givers = c.execute("SELECT * FROM (" + base + ") x WHERE tax > 0 ORDER BY tax DESC, id LIMIT 25", args).fetchall()
    league = c.execute(
        "SELECT n.code, n.name, COUNT(DISTINCT u.id) AS citizens, COALESCE(SUM(o.price) FILTER (WHERE o.status='completed'),0) AS output, "
        "COUNT(o.id) FILTER (WHERE o.status='completed') AS orders, a.balance AS treasury FROM nations n JOIN accounts a ON a.kind='nation' AND a.owner_id=n.id "
        "LEFT JOIN users u ON u.nation_id=n.id LEFT JOIN orders o ON o.seller_id=u.id WHERE n.active AND n.code IS NOT NULL "
        "GROUP BY n.id, a.balance HAVING COUNT(DISTINCT u.id) > 0 ORDER BY output DESC, n.name LIMIT 80").fetchall()
    return [{**r, "rank": rank_name(r["score"])} for r in top], givers, league

# ---- stamps earned on the passport
STAMPS = [("first_sale", "First sale"), ("first_buy", "First purchase"), ("voter", "Voter"), ("ten", "Ten orders"), ("qualified", "Qualified"),
          ("office", "Held office"), ("juror", "Juror"), ("business", "In business")]


def stamps(c, uid):
    r = c.execute("SELECT (SELECT COUNT(*) FROM orders o WHERE o.seller_id=u.id AND o.status='completed') AS sold, "
                  "(SELECT COUNT(*) FROM orders o WHERE o.buyer_id=u.id AND o.status='completed') AS bought, "
                  "(SELECT COUNT(*) FROM votes v WHERE v.voter_id=u.id) AS votes, "
                  "(SELECT COUNT(*) FROM qualifications q WHERE q.user_id=u.id AND q.status='checked') AS checked, "
                  "(SELECT COUNT(*) FROM elections e WHERE e.winner_id=u.id) + (SELECT COUNT(*) FROM nations n WHERE n.governor_id=u.id) AS office, "
                  "(SELECT COUNT(*) FROM jurors j WHERE j.user_id=u.id AND j.vote IS NOT NULL) AS juror, "
                  "(SELECT COUNT(*) FROM shops s WHERE s.owner_id=u.id) AS shop FROM users u WHERE u.id=%s", (uid,)).fetchone()
    have = {"first_sale": r["sold"] > 0, "first_buy": r["bought"] > 0, "voter": r["votes"] > 0, "ten": r["sold"] + r["bought"] >= 10,
            "qualified": r["checked"] > 0, "office": r["office"] > 0, "juror": r["juror"] > 0, "business": r["shop"] > 0}
    return [{"key": k, "name": name, "on": have[k]} for k, name in STAMPS]
