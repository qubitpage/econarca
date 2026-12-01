"""Groups: citizens gather around an interest, a trade or a place, post there, comment and see each other.
An open group is joined at once; a closed one by request, and only its members read its posts."""

TOPICS = {"trades": "Trades and construction", "farming": "Farming and gardening", "food": "Food and cooking", "tech": "Technology",
          "crafts": "Crafts and making", "business": "Business", "local": "Local life", "culture": "Culture and arts",
          "sport": "Sport and outdoors", "learning": "Learning and languages", "other": "Other"}
MAX_OWNED, POSTS_A_DAY = 5, 20

GROUP = ("SELECT g.*, n.name AS nation_name, n.code AS nation_code, u.display_name AS owner_name, u.is_demo AS owner_demo, "
         "(SELECT COUNT(*) FROM club_members m WHERE m.club_id=g.id AND m.accepted) AS members, "
         "(SELECT COUNT(*) FROM club_posts p WHERE p.club_id=g.id AND NOT p.removed) AS posts "
         "FROM clubs g LEFT JOIN nations n ON n.id=g.nation_id JOIN users u ON u.id=g.owner_id WHERE NOT g.deleted ")


def _name(c, name, but=0):
    name = " ".join(name.split())[:80]
    if len(name) < 3:
        raise ValueError("Give the group a name.")
    if c.execute("SELECT 1 FROM clubs WHERE lower(name)=lower(%s) AND NOT deleted AND id<>%s", (name, but)).fetchone():
        raise ValueError("A group with this name already exists.")
    return name


def create(c, uid, name, about, topic, country_only, closed):
    name = _name(c, name)
    if c.execute("SELECT COUNT(*) AS n FROM clubs WHERE owner_id=%s AND NOT deleted", (uid,)).fetchone()["n"] >= MAX_OWNED:
        raise ValueError("You can run up to five groups.")
    nation = c.execute("SELECT nation_id FROM users WHERE id=%s", (uid,)).fetchone()["nation_id"] if country_only else None
    gid = c.execute("INSERT INTO clubs(owner_id, nation_id, name, about, topic, closed) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                    (uid, nation, name, about.strip()[:2000], topic if topic in TOPICS else "other", bool(closed))).fetchone()["id"]
    c.execute("INSERT INTO club_members(club_id, user_id, role) VALUES (%s,%s,'owner')", (gid, uid))
    return gid


def get(c, gid):
    return c.execute(GROUP + "AND g.id=%s", (gid,)).fetchone()


def membership(c, gid, uid):
    return c.execute("SELECT * FROM club_members WHERE club_id=%s AND user_id=%s", (gid, uid)).fetchone() if uid else None


def _owner(c, gid, uid):
    g = get(c, gid)
    if not g or g["owner_id"] != uid:
        raise ValueError("Only the owner of the group can do that.")
    return g


def _member(c, gid, uid):
    m = membership(c, gid, uid)
    if not m or not m["accepted"]:
        raise ValueError("Join the group first.")
    return m


def join(c, gid, uid):
    g = get(c, gid)
    if not g:
        raise ValueError("This group no longer exists.")
    c.execute("INSERT INTO club_members(club_id, user_id, accepted) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (gid, uid, not g["closed"]))
    return not g["closed"]


def leave(c, gid, uid):
    g = get(c, gid)
    if g and g["owner_id"] == uid:
        raise ValueError("The owner cannot leave. Delete the group instead.")
    c.execute("DELETE FROM club_members WHERE club_id=%s AND user_id=%s", (gid, uid))


def answer(c, gid, owner, target, yes):
    _owner(c, gid, owner)
    if yes:
        c.execute("UPDATE club_members SET accepted=true, joined_at=now() WHERE club_id=%s AND user_id=%s AND NOT accepted", (gid, target))
    else:
        c.execute("DELETE FROM club_members WHERE club_id=%s AND user_id=%s AND NOT accepted", (gid, target))


def remove_member(c, gid, owner, target):
    _owner(c, gid, owner)
    if target != owner:
        c.execute("DELETE FROM club_members WHERE club_id=%s AND user_id=%s", (gid, target))


def edit(c, gid, owner, name, about, topic, closed):
    g = _owner(c, gid, owner)
    c.execute("UPDATE clubs SET name=%s, about=%s, topic=%s, closed=%s WHERE id=%s",
              (_name(c, name, gid), about.strip()[:2000], topic if topic in TOPICS else g["topic"], bool(closed), gid))
    if not closed:                                   # an opened group lets the waiting requests in
        c.execute("UPDATE club_members SET accepted=true WHERE club_id=%s AND NOT accepted", (gid,))


def delete(c, gid, uid, admin=False):
    g = get(c, gid)
    if not g or (g["owner_id"] != uid and not admin):
        raise ValueError("Only the owner of the group can do that.")
    c.execute("UPDATE clubs SET deleted=true WHERE id=%s", (gid,))
    return g


def post(c, gid, uid, body, photo="", listing_id=None):
    from . import guard
    _member(c, gid, uid)
    body = body.strip()[:3000]
    if not body and not photo and not listing_id:
        raise ValueError("Write something or add a photo.")
    guard.check(body)
    if body and guard.duplicate(c, "club_posts", "author_id", uid, body, days=2, extra="AND club_id=%s", params=(gid,), gone="removed"):
        raise ValueError("You already posted this text in this group.")
    if c.execute("SELECT COUNT(*) AS n FROM club_posts WHERE author_id=%s AND created_at > now() - interval '1 day'", (uid,)).fetchone()["n"] >= POSTS_A_DAY:
        raise ValueError("Twenty posts a day is the limit.")
    if listing_id and c.execute("SELECT 1 FROM club_posts WHERE club_id=%s AND listing_id=%s AND created_at > now() - interval '7 days' AND NOT removed",
                                (gid, listing_id)).fetchone():
        raise ValueError("This offer was shared in this group in the last seven days.")
    return c.execute("INSERT INTO club_posts(club_id, author_id, body, photo, listing_id) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                     (gid, uid, body, photo, listing_id)).fetchone()["id"]


def comment(c, pid, uid, body):
    p = c.execute("SELECT p.club_id FROM club_posts p JOIN clubs g ON g.id=p.club_id WHERE p.id=%s AND NOT p.removed AND NOT g.deleted", (pid,)).fetchone()
    if not p:
        raise ValueError("This post no longer exists.")
    _member(c, p["club_id"], uid)
    body = body.strip()[:1000]
    if not body:
        raise ValueError("Write a comment first.")
    from . import guard
    guard.check(body)
    c.execute("INSERT INTO club_comments(post_id, author_id, body) VALUES (%s,%s,%s)", (pid, uid, body))
    return p["club_id"]


def edit_post(c, pid, uid, body):
    """Only the author changes a post. Returns the group id."""
    from . import guard
    body = (body or "").strip()[:3000]
    p = c.execute("SELECT club_id, author_id, photo, listing_id FROM club_posts WHERE id=%s AND NOT removed", (pid,)).fetchone()
    if not p or p["author_id"] != uid:
        raise ValueError("Only the author can change this post.")
    if not body and not p["photo"] and not p["listing_id"]:
        raise ValueError("Write something or add a photo.")
    guard.check(body)
    c.execute("UPDATE club_posts SET body=%s, edited_at=now() WHERE id=%s", (body, pid))
    return p["club_id"]


def edit_comment(c, cid, uid, body):
    """Only the author changes a comment. Returns the group id."""
    from . import guard
    body = (body or "").strip()[:1000]
    if not body:
        raise ValueError("Write a comment first.")
    x = c.execute("SELECT x.author_id, p.club_id FROM club_comments x JOIN club_posts p ON p.id=x.post_id WHERE x.id=%s AND NOT x.removed", (cid,)).fetchone()
    if not x or x["author_id"] != uid:
        raise ValueError("Only the author can change this comment.")
    guard.check(body)
    c.execute("UPDATE club_comments SET body=%s, edited_at=now() WHERE id=%s", (body, cid))
    return x["club_id"]


def remove_post(c, pid, uid, admin=False):
    """The author, the owner of the group or an admin takes a post down. Returns (group id, title for the audit log, was it someone else's)."""
    p = c.execute("SELECT p.*, g.owner_id FROM club_posts p JOIN clubs g ON g.id=p.club_id WHERE p.id=%s AND NOT p.removed", (pid,)).fetchone()
    if not p or not (p["author_id"] == uid or p["owner_id"] == uid or admin):
        raise ValueError("You cannot remove this post.")
    c.execute("UPDATE club_posts SET removed=true WHERE id=%s", (pid,))
    return p["club_id"], p["body"][:80], p["author_id"] != uid and p["owner_id"] != uid


def remove_comment(c, cid, uid, admin=False):
    x = c.execute("SELECT x.*, p.club_id, g.owner_id FROM club_comments x JOIN club_posts p ON p.id=x.post_id JOIN clubs g ON g.id=p.club_id "
                  "WHERE x.id=%s AND NOT x.removed", (cid,)).fetchone()
    if not x or not (x["author_id"] == uid or x["owner_id"] == uid or admin):
        raise ValueError("You cannot remove this comment.")
    c.execute("UPDATE club_comments SET removed=true WHERE id=%s", (cid,))
    return x["club_id"]


def members(c, gid, pending=False):
    return c.execute("SELECT u.id, u.display_name, u.profession, u.city, u.photo, u.is_demo, m.role, m.accepted FROM club_members m JOIN users u ON u.id=m.user_id "
                     "WHERE m.club_id=%s AND (m.accepted OR %s) AND NOT u.deleted ORDER BY m.accepted, (m.role='owner') DESC, m.joined_at, u.id LIMIT 500",
                     (gid, pending)).fetchall()


def posts(c, gid, limit=40):
    rows = c.execute("SELECT p.*, u.display_name, u.photo AS author_photo, u.is_demo, l.title AS listing_title, l.price AS listing_price, l.photo AS listing_photo, "
                     "l.city AS listing_city FROM club_posts p JOIN users u ON u.id=p.author_id LEFT JOIN listings l ON l.id=p.listing_id AND l.active AND NOT l.deleted "
                     "WHERE p.club_id=%s AND NOT p.removed ORDER BY p.id DESC LIMIT %s", (gid, limit)).fetchall()
    by = {}
    if rows:
        for x in c.execute("SELECT x.*, u.display_name, u.is_demo FROM club_comments x JOIN users u ON u.id=x.author_id "
                           "WHERE x.post_id = ANY(%s) AND NOT x.removed ORDER BY x.id", ([r["id"] for r in rows],)).fetchall():
            by.setdefault(x["post_id"], []).append(x)
    return [dict(r, comments=by.get(r["id"], [])) for r in rows]


def listing(c, uid=None, q="", topic="", nation_id=None, mine=False):
    sql, args = GROUP, []
    if q.strip():
        sql += "AND (g.name ILIKE %s OR g.about ILIKE %s) "
        args += ["%" + q.strip()[:60].replace("%", "") + "%"] * 2
    if topic in TOPICS:
        sql += "AND g.topic=%s "
        args.append(topic)
    if nation_id:
        sql += "AND g.nation_id=%s "
        args.append(nation_id)
    if mine and uid:
        sql += "AND EXISTS (SELECT 1 FROM club_members m WHERE m.club_id=g.id AND m.user_id=%s) "
        args.append(uid)
    return c.execute(sql + "ORDER BY members DESC, g.id DESC LIMIT 80", args).fetchall()


def of_user(c, uid):
    return c.execute("SELECT g.id, g.name, g.topic FROM club_members m JOIN clubs g ON g.id=m.club_id WHERE m.user_id=%s AND m.accepted AND NOT g.deleted "
                     "ORDER BY g.name LIMIT 30", (uid,)).fetchall()


def waiting(c, uid):
    """Requests to join that wait for this owner."""
    return c.execute("SELECT COUNT(*) AS n FROM club_members m JOIN clubs g ON g.id=m.club_id WHERE g.owner_id=%s AND NOT g.deleted AND NOT m.accepted", (uid,)).fetchone()["n"]


def gone(c, uid):
    """An account is deleted: memberships end; a group they owned passes to its longest-standing member, or closes when empty."""
    for g in c.execute("SELECT id FROM clubs WHERE owner_id=%s AND NOT deleted", (uid,)).fetchall():
        heir = c.execute("SELECT user_id FROM club_members WHERE club_id=%s AND accepted AND user_id<>%s ORDER BY joined_at, user_id LIMIT 1", (g["id"], uid)).fetchone()
        if heir:
            c.execute("UPDATE clubs SET owner_id=%s WHERE id=%s", (heir["user_id"], g["id"]))
            c.execute("UPDATE club_members SET role='owner' WHERE club_id=%s AND user_id=%s", (g["id"], heir["user_id"]))
        else:
            c.execute("UPDATE clubs SET deleted=true WHERE id=%s", (g["id"],))
    c.execute("DELETE FROM club_members WHERE user_id=%s", (uid,))
    c.execute("UPDATE club_posts SET removed=true WHERE author_id=%s", (uid,))
    c.execute("UPDATE club_comments SET removed=true WHERE author_id=%s", (uid,))
