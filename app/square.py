"""The town square: what citizens and businesses post, with comments and reactions.

Every country has its own square. A citizen posts on the square of their own country; posting on another country's square is
allowed a few times a day. Everything written passes the checks in guard.py (rude words, duplicates, link floods, shouting)."""
from . import core, guard, kyc

PER_DAY, ABROAD_PER_DAY, COMMENTS_PER_HOUR = 20, 3, 60
REACTIONS = [("like", "\U0001F44D", "Like"), ("love", "\u2764\uFE0F", "Love"), ("haha", "\U0001F602", "Funny"),
             ("wow", "\U0001F62E", "Surprising"), ("sad", "\U0001F622", "Sad"), ("clap", "\U0001F44F", "Well done")]
KINDS = [k for k, _, _ in REACTIONS]

SQL = ("SELECT p.*, u.display_name, u.photo AS author_photo, u.handle, u.is_demo, s.name AS shop_name, s.slug AS shop_slug, n.code AS nation_code, "
       "un.code AS author_country, l.title AS listing_title, l.price AS listing_price, l.photo AS listing_photo, "
       "(SELECT COUNT(*) FROM post_likes k WHERE k.post_id=p.id) AS likes, "
       "(SELECT COALESCE(json_object_agg(kind, k), '{}') FROM (SELECT kind, COUNT(*) AS k FROM post_likes WHERE post_id=p.id GROUP BY kind) r) AS reactions, "
       "(SELECT COUNT(*) FROM post_comments m WHERE m.post_id=p.id AND NOT m.deleted) AS comments, "
       "(SELECT kind FROM post_likes k WHERE k.post_id=p.id AND k.user_id=%(me)s) AS my_reaction "
       "FROM posts p JOIN users u ON u.id=p.author_id JOIN nations n ON n.id=p.nation_id LEFT JOIN nations un ON un.id=u.nation_id "
       "LEFT JOIN shops s ON s.id=p.shop_id "
       "LEFT JOIN listings l ON l.id=p.listing_id AND l.active AND NOT l.deleted WHERE NOT p.deleted AND NOT u.deleted AND NOT u.suspended ")


def latest(c, nation_id, n=6, me=0):
    return c.execute(SQL + "AND p.nation_id=%(n)s ORDER BY p.id DESC LIMIT %(k)s", {"me": me, "n": nation_id, "k": n}).fetchall()


def feed(c, me, nation_id=None, before=0, n=20, pid=None):
    where = ("AND p.nation_id=%(n)s " if nation_id else "") + ("AND p.id < %(b)s " if before else "") + ("AND p.id=%(p)s " if pid else "")
    rows = c.execute(SQL + where + "ORDER BY p.id DESC LIMIT %(k)s", {"me": me or 0, "n": nation_id, "b": before, "k": n, "p": pid}).fetchall()
    ids = [r["id"] for r in rows]
    com = {}
    if ids:
        for m in c.execute("SELECT m.*, u.display_name, u.handle, u.photo AS author_photo FROM post_comments m JOIN users u ON u.id=m.author_id "
                           "WHERE m.post_id = ANY(%s) AND NOT m.deleted AND NOT u.deleted ORDER BY m.id", (ids,)).fetchall():
            com.setdefault(m["post_id"], []).append(m)
    return [dict(r, thread=com.get(r["id"], [])[-50:]) for r in rows]


def _writer(c, uid):
    u = c.execute("SELECT id, nation_id, is_demo, suspended FROM users WHERE id=%s", (uid,)).fetchone()
    if not u or u["suspended"]:
        raise ValueError("This account cannot post.")
    return u


def add(c, uid, body, photo="", as_shop=False, listing_id=None, nation_id=None):
    u = _writer(c, uid)
    body = (body or "").strip()[:4000]
    if not body and not photo and not listing_id:
        raise ValueError("Write something or add a photo.")
    guard.check(body)
    if body and guard.duplicate(c, "posts", "author_id", uid, body):
        raise ValueError("You already posted this text. Change it or post something new.")
    if c.execute("SELECT COUNT(*) AS k FROM posts WHERE author_id=%s AND created_at > now() - interval '1 day'", (uid,)).fetchone()["k"] >= PER_DAY:
        raise ValueError("Twenty posts a day is the limit.")
    kyc.check_post(c, uid, "posts", "author_id")
    target = nation_id or u["nation_id"]
    if target != u["nation_id"]:
        if not c.execute("SELECT 1 FROM nations WHERE id=%s AND active", (target,)).fetchone():
            raise ValueError("This country is not open yet.")
        if c.execute("SELECT COUNT(*) AS k FROM posts WHERE author_id=%s AND nation_id<>%s AND created_at > now() - interval '1 day'",
                     (uid, u["nation_id"])).fetchone()["k"] >= ABROAD_PER_DAY:
            raise ValueError("You can post on the square of another country three times a day.")
    shop = c.execute("SELECT id FROM shops WHERE owner_id=%s", (uid,)).fetchone() if as_shop else None
    if listing_id and not c.execute("SELECT 1 FROM listings WHERE id=%s AND seller_id=%s", (listing_id, uid)).fetchone():
        listing_id = None
    return c.execute("INSERT INTO posts(nation_id, author_id, shop_id, listing_id, body, photo) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                     (target, uid, shop["id"] if shop else None, listing_id, body, photo or "")).fetchone()["id"]


def edit(c, pid, uid, body):
    body = (body or "").strip()[:4000]
    p = c.execute("SELECT author_id, photo, listing_id FROM posts WHERE id=%s AND NOT deleted", (pid,)).fetchone()
    if not p or p["author_id"] != uid:
        raise ValueError("Only the author can change this post.")
    if not body and not p["photo"] and not p["listing_id"]:
        raise ValueError("Write something or add a photo.")
    guard.check(body)
    c.execute("UPDATE posts SET body=%s, edited_at=now() WHERE id=%s", (body, pid))


def react(c, pid, uid, kind="like"):
    """Set, change or take back a reaction. The same reaction twice takes it back. Returns the reaction now held, or None."""
    if kind not in KINDS:
        kind = "like"
    if not c.execute("SELECT 1 FROM posts WHERE id=%s AND NOT deleted", (pid,)).fetchone():
        raise ValueError("This post no longer exists.")
    old = c.execute("DELETE FROM post_likes WHERE post_id=%s AND user_id=%s RETURNING kind", (pid, uid)).fetchone()
    if old and old["kind"] == kind:
        return None
    c.execute("INSERT INTO post_likes(post_id, user_id, kind) VALUES (%s,%s,%s)", (pid, uid, kind))
    return kind


def like(c, pid, uid):
    return react(c, pid, uid, "like") is not None


def comment(c, pid, uid, body):
    _writer(c, uid)
    body = (body or "").strip()[:2000]
    if not body:
        raise ValueError("Write a comment first.")
    if not c.execute("SELECT 1 FROM posts WHERE id=%s AND NOT deleted", (pid,)).fetchone():
        raise ValueError("This post no longer exists.")
    guard.check(body)
    if guard.duplicate(c, "post_comments", "author_id", uid, body, days=1, extra="AND post_id=%s", params=(pid,)):
        raise ValueError("You already wrote this comment here.")
    if c.execute("SELECT COUNT(*) AS k FROM post_comments WHERE author_id=%s AND created_at > now() - interval '1 hour'", (uid,)).fetchone()["k"] >= COMMENTS_PER_HOUR:
        raise ValueError("Too many comments in a short time. Wait a little and try again.")
    return c.execute("INSERT INTO post_comments(post_id, author_id, body) VALUES (%s,%s,%s) RETURNING id", (pid, uid, body)).fetchone()["id"]


def edit_comment(c, cid, uid, body):
    body = (body or "").strip()[:2000]
    if not body:
        raise ValueError("Write a comment first.")
    m = c.execute("SELECT author_id FROM post_comments WHERE id=%s AND NOT deleted", (cid,)).fetchone()
    if not m or m["author_id"] != uid:
        raise ValueError("Only the author can change this comment.")
    guard.check(body)
    c.execute("UPDATE post_comments SET body=%s, edited_at=now() WHERE id=%s", (body, cid))


def remove_comment(c, cid, uid, admin=False):
    """The comment's author, the author of the post, or an admin can remove a comment. Returns the post id."""
    r = c.execute("UPDATE post_comments m SET deleted=true FROM posts p WHERE m.id=%s AND p.id=m.post_id AND NOT m.deleted "
                  "AND (m.author_id=%s OR p.author_id=%s OR %s) RETURNING m.post_id", (cid, uid, uid, admin)).fetchone()
    if not r:
        raise ValueError("You cannot remove this comment.")
    return r["post_id"]


def remove(c, pid, uid, admin=False):
    if not c.execute("UPDATE posts SET deleted=true WHERE id=%s AND (author_id=%s OR %s) RETURNING id", (pid, uid, admin)).fetchone():
        raise ValueError("You cannot remove this post.")