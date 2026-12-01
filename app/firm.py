"""Companies: a citizen founds a firm, invites citizens who accept, and listings can be offered under the firm's name.
The seller of a listing stays the citizen: the firm is a public name and a team, it holds no money."""

MAX_PEOPLE = 50


def mine(c, uid):
    return c.execute("SELECT f.*, m.role FROM firm_members m JOIN firms f ON f.id=m.firm_id WHERE m.user_id=%s AND m.accepted AND NOT f.closed", (uid,)).fetchone()


def invites(c, uid):
    return c.execute("SELECT f.id, f.name, u.display_name AS founder FROM firm_members m JOIN firms f ON f.id=m.firm_id JOIN users u ON u.id=f.founder_id "
                     "WHERE m.user_id=%s AND NOT m.accepted AND NOT f.closed ORDER BY f.id", (uid,)).fetchall()


def _name(name):
    name = " ".join(name.split())[:80]
    if len(name) < 3:
        raise ValueError("Give the company a name.")
    return name


def found(c, uid, name, about):
    name = _name(name)
    if mine(c, uid):
        raise ValueError("You already belong to a company. Leave it first.")
    if c.execute("SELECT 1 FROM firms WHERE lower(name)=lower(%s) AND NOT closed", (name,)).fetchone():
        raise ValueError("A company with this name already exists.")
    nation = c.execute("SELECT nation_id FROM users WHERE id=%s", (uid,)).fetchone()["nation_id"]
    fid = c.execute("INSERT INTO firms(founder_id, nation_id, name, about) VALUES (%s,%s,%s,%s) RETURNING id", (uid, nation, name, about.strip()[:2000])).fetchone()["id"]
    c.execute("INSERT INTO firm_members(firm_id, user_id, role, accepted) VALUES (%s,%s,'founder',true)", (fid, uid))
    return fid


def _founder(c, uid, fid=None):
    f = mine(c, uid)
    if not f or f["role"] != "founder" or (fid is not None and f["id"] != fid):
        raise ValueError("Only the founder can do that.")
    return f


def edit(c, uid, fid, name, about):
    f = _founder(c, uid, fid)
    name = _name(name)
    if c.execute("SELECT 1 FROM firms WHERE lower(name)=lower(%s) AND NOT closed AND id<>%s", (name, f["id"])).fetchone():
        raise ValueError("A company with this name already exists.")
    c.execute("UPDATE firms SET name=%s, about=%s WHERE id=%s", (name, about.strip()[:2000], f["id"]))


def invite(c, uid, fid, target):
    f = _founder(c, uid, fid)
    t = c.execute("SELECT id FROM users WHERE id=%s AND NOT is_demo AND NOT deleted AND NOT suspended", (target,)).fetchone()
    if not t or target == uid:
        raise ValueError("No citizen has that number.")
    if c.execute("SELECT COUNT(*) AS n FROM firm_members WHERE firm_id=%s", (f["id"],)).fetchone()["n"] >= MAX_PEOPLE:
        raise ValueError("A company can have up to 50 people for now.")
    c.execute("INSERT INTO firm_members(firm_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (f["id"], target))


def answer(c, uid, fid, accept):
    if not accept:
        c.execute("DELETE FROM firm_members WHERE firm_id=%s AND user_id=%s AND NOT accepted", (fid, uid))
        return
    if mine(c, uid):
        raise ValueError("You already belong to a company. Leave it first.")
    if not c.execute("UPDATE firm_members m SET accepted=true, joined_at=now() FROM firms f WHERE f.id=m.firm_id AND NOT f.closed AND m.firm_id=%s AND m.user_id=%s "
                     "AND NOT m.accepted RETURNING m.user_id", (fid, uid)).fetchone():
        raise ValueError("This invitation is no longer open.")


def _out(c, fid, uid):
    c.execute("DELETE FROM firm_members WHERE firm_id=%s AND user_id=%s", (fid, uid))
    c.execute("UPDATE listings SET firm_id=NULL WHERE firm_id=%s AND seller_id=%s", (fid, uid))


def leave(c, uid, fid):
    f = mine(c, uid)
    if not f or f["id"] != fid:
        return
    if f["role"] == "founder":
        raise ValueError("The founder cannot leave. Close the company instead.")
    _out(c, fid, uid)


def remove(c, uid, fid, target):
    f = _founder(c, uid, fid)
    if target != uid:
        _out(c, f["id"], target)


def close(c, uid, fid):
    f = _founder(c, uid, fid)
    wind_up(c, f["id"])


def wind_up(c, fid):
    c.execute("UPDATE firms SET closed=true WHERE id=%s", (fid,))
    c.execute("UPDATE listings SET firm_id=NULL WHERE firm_id=%s", (fid,))
    c.execute("DELETE FROM firm_members WHERE firm_id=%s", (fid,))


def gone(c, uid):
    """A citizen's account is deleted: their firm closes, their memberships and invitations end."""
    for f in c.execute("SELECT id FROM firms WHERE founder_id=%s AND NOT closed", (uid,)).fetchall():
        wind_up(c, f["id"])
    c.execute("UPDATE listings SET firm_id=NULL WHERE seller_id=%s", (uid,))
    c.execute("DELETE FROM firm_members WHERE user_id=%s", (uid,))


def view(c, fid):
    f = c.execute("SELECT f.*, n.name AS nation_name, n.code AS nation_code, u.display_name AS founder_name FROM firms f JOIN nations n ON n.id=f.nation_id "
                  "JOIN users u ON u.id=f.founder_id WHERE f.id=%s AND NOT f.closed", (fid,)).fetchone()
    if not f:
        return None, []
    people = c.execute("SELECT u.id, u.display_name, u.profession, u.city, u.photo, m.role, m.accepted FROM firm_members m JOIN users u ON u.id=m.user_id "
                       "WHERE m.firm_id=%s ORDER BY (m.role='founder') DESC, m.joined_at, u.id", (fid,)).fetchall()
    return f, people
