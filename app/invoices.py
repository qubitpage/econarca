"""Automatic invoices (J10). When a sale by a business (a citizen with a shop page) completes, Econarca issues an invoice from the seller to
the buyer with both parties' details from their profiles, and the USDC amount converted at that moment into the seller's and the buyer's
local currencies (rates: ExchangeRate-API, backup ECB via Frankfurter). Both see it under Invoices and can print it or save it as PDF.
The seller stays responsible for their country's invoicing and tax rules (for example national e-invoicing systems)."""
import datetime

from . import core, fx


def _party(c, uid):
    u = c.execute("SELECT u.id, u.display_name, u.email, u.city, u.bill_name, u.bill_address, u.bill_tax_id, n.code, n.name AS country "
                  "FROM users u JOIN nations n ON n.id=u.nation_id WHERE u.id=%s", (uid,)).fetchone()
    s = c.execute("SELECT name, legal_name, company_no, vat_no, verified_name, verified_address, verified_at FROM shops WHERE owner_id=%s", (uid,)).fetchone()
    k = c.execute("SELECT legal_name FROM kyc_docs WHERE user_id=%s AND status='approved' ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    p = {"id": uid, "name": u["bill_name"] or (s and (s["verified_name"] or s["legal_name"])) or (k and k["legal_name"]) or u["display_name"],
         "address": u["bill_address"] or (s and s["verified_address"]) or ", ".join(x for x in (u["city"], u["country"]) if x),
         "tax_id": u["bill_tax_id"] or (s and (s["vat_no"] or s["company_no"])) or "", "country": u["code"] or "", "email": u["email"],
         "business": bool(s), "verified": bool(s and s["verified_at"]) or bool(k)}
    if s:
        p["shop"] = s["name"]
    return p


def _rate(code):
    r = fx.rates()
    v = r["rates"].get(code)
    return {"code": code, "rate": v, "source": r.get("source", "ExchangeRate-API"), "rate_time": r.get("updated", 0)} if v else {"code": code, "rate": None}


def issue(c, o):
    """Issue the invoice for a completed order if the seller is a business and none exists yet. Returns the invoice id or None."""
    if c.execute("SELECT 1 FROM invoices WHERE order_id=%s", (o["id"],)).fetchone():
        return None
    if not c.execute("SELECT 1 FROM shops WHERE owner_id=%s", (o["seller_id"],)).fetchone():
        return None
    seller, buyer = _party(c, o["seller_id"]), _party(c, o["buyer_id"])
    seq = c.execute("SELECT COUNT(*) + 1 AS n FROM invoices WHERE seller_id=%s", (o["seller_id"],)).fetchone()["n"]
    number = f"ECN-{o['seller_id']}-{datetime.date.today().year}-{seq:05d}"
    paid = o["price"]                      # after a partial refund the order's price is already the part that was paid (core.give_back)
    lines = [{"title": o["title"], "qty": 1, "amount": paid}]
    if o.get("import_duty"):
        lines.append({"title": "In-game import duty (Econarca nation treasury, not a real-world tax)", "qty": 1, "amount": o["import_duty"], "game": True})
    rates = {"usdc_usd": 1.0, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "seller": _rate(fx.currency(seller["country"])), "buyer": _rate(fx.currency(buyer["country"]))}
    kind = "B2B" if buyer["business"] else "B2C"
    return c.execute("INSERT INTO invoices(order_id, seller_id, buyer_id, number, kind, currency, amount, seller, buyer, lines, rates) "
                     "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                     (o["id"], o["seller_id"], o["buyer_id"], number, kind, o.get("currency") or "test", paid,
                      core.Jsonb(seller), core.Jsonb(buyer), core.Jsonb(lines), core.Jsonb(rates))).fetchone()["id"]


def fix_amounts(c):
    """Correct invoices issued before v0.121.2, which subtracted a partial refund twice."""
    for i in c.execute("SELECT i.id, o.price, i.lines FROM invoices i JOIN orders o ON o.id=i.order_id WHERE i.amount <> o.price").fetchall():
        lines = [dict(l, amount=i["price"]) if not l.get("game") else l for l in i["lines"]]
        c.execute("UPDATE invoices SET amount=%s, lines=%s WHERE id=%s", (i["price"], core.Jsonb(lines), i["id"]))


def catch_up(c, limit=50):
    """Invoices for completed business orders that have none yet (any completion path)."""
    rows = c.execute("SELECT o.* FROM orders o JOIN shops s ON s.owner_id=o.seller_id LEFT JOIN invoices i ON i.order_id=o.id "
                     "WHERE o.status='completed' AND i.id IS NULL ORDER BY o.id LIMIT %s", (limit,)).fetchall()
    return sum(1 for o in rows if issue(c, o))


def mine(c, uid):
    return c.execute("SELECT * FROM invoices WHERE seller_id=%s OR buyer_id=%s ORDER BY id DESC LIMIT 200", (uid, uid)).fetchall()


def save_details(c, uid, name, address, tax_id):
    c.execute("UPDATE users SET bill_name=%s, bill_address=%s, bill_tax_id=%s WHERE id=%s",
              (" ".join(str(name or "").split())[:160], str(address or "").strip()[:300], str(tax_id or "").strip()[:60], uid))
