"""The map of Econarca in plain words: every menu entry with one line on what it is for.
The same lines feed the Menu page, the guide, the first-visit tour and the "What is this page?" note on each page."""
import re
from urllib.parse import quote

# (key, name, what it is for, needs an account, needs a country)
MENU = [
    ("Buy and sell", [
        ("feed", "Buy", "Everything on offer: services, on-site work, shop goods, second-hand items and local food. Filter by country, city, market or category.", False, False),
        ("businesses", "Businesses", "Shops, workshops, farms and professionals by country, city and trade.", False, False),
        ("sell", "Sell", "Offer a service, a job you can do, a product or something you no longer need. You set the price; buyers pay into escrow.", True, False),
        ("mylistings", "My listings", "Edit, pause or delete what you offer, and replace its photos.", True, False),
        ("orders", "Orders", "What you bought and what you sold. Mark as delivered, confirm, release a stage, cancel, refund or open a dispute here.", True, False),
        ("wallet", "Wallet", "Your balance and every payment in and out. In the pilot you claim free test USDC here.", True, False),
        ("messages", "Messages", "Private conversations. A new contact asks first; you accept or decline.", True, False),
        ("shop", "My business page", "Your page for what you sell or offer, found on Google. Add a team to make it a company.", True, False),
    ]),
    ("My country", [
        ("country", "Country home", "Your country's five markets, its treasury, its governor and the latest listings.", False, True),
        ("assembly", "Assembly", "Elect the governor every month, stand as a candidate, and see the taxes the governor sets.", False, True),
        ("treasury", "Treasury", "The country's public money: where it comes from, how citizens decide to spend it, and where it went.", False, True),
        ("paper", "Newspaper", "Notices, job offers and events posted by citizens, beside the official gazette.", False, True),
        ("city", "My city", "The people and listings of your city or village, and its elected mayor.", True, True),
        ("court", "Court", "Disputes between buyer and seller are settled first by talking, then by three qualified reviewers with a long, clean record. Never by lot.", True, False),
        ("customs", "Customs", "The import duty each country charges on goods bought from abroad, and the trade between countries.", False, False),
    ]),
    ("People", [
        ("groups", "Groups", "Gather around a trade, an interest or a place. Post, comment and meet the other members.", False, False),
        ("ranks", "Ranks", "Citizens with the best standing, the biggest contributors, and how countries compare.", False, False),
        ("invite", "Invite", "Your invitation link, and the monthly bonus shared with citizens who bring in real trade.", True, False),
    ]),
    ("Me", [
        ("passport", "Passport", "Your home: identity, standing, the stamps you earned and the doors to every institution.", True, False),
        ("me", "Edit my details", "Photo, place, profession, qualifications, CV, social links and password.", True, False),
        ("profile", "See my public page", "How other citizens see you.", True, False),
    ]),
    ("The whole economy", [
        ("world", "World", "The map: continents, countries and cities. Enter any open country to look around.", False, False),
        ("nations", "Nations", "All countries with their citizens, output and tax rates.", False, False),
        ("stats", "Statistics office", "Public figures of the whole economy.", False, False),
        ("transparency", "Transparency", "Proof that every unit of money is accounted for, and any announced change of commission.", False, False),
        ("contact", "Contact and bug reports", "Write to us, or report a bug with screenshots so we can fix it.", False, False),
    ]),
]
FIXED = {"feed": "/feed", "businesses": "/businesses", "sell": "/listings/new", "mylistings": "/my/listings", "orders": "/orders", "wallet": "/wallet", "messages": "/messages", "shop": "/shop",
         "firm": "/firm", "court": "/court", "customs": "/customs", "groups": "/groups", "ranks": "/ranks", "invite": "/invite", "passport": "/passport", "me": "/me",
         "world": "/world", "nations": "/nations", "stats": "/stats", "transparency": "/transparency", "contact": "/contact"}
BY_KEY = {key: (name, what) for _, items in MENU for key, name, what, _, _ in items}

# which note explains which page; first match wins
PAGES = [(r"^/c/[A-Za-z]{2}/assembly", "assembly"), (r"^/c/[A-Za-z]{2}/treasury", "treasury"), (r"^/c/[A-Za-z]{2}/paper", "paper"), (r"^/c/[A-Za-z]{2}/city/", "city"), (r"^/c/[A-Za-z]{2}$", "country"),
         (r"^/(feed|market/)", "feed"), (r"^/businesses", "businesses"), (r"^/listings/new", "sell"), (r"^/my/listings", "mylistings"), (r"^/orders", "orders"), (r"^/wallet", "wallet"),
         (r"^/messages", "messages"), (r"^/shop(/edit)?$", "shop"), (r"^/firm", "shop"), (r"^/court", "court"), (r"^/customs", "customs"), (r"^/group", "groups"),
         (r"^/ranks", "ranks"), (r"^/invite", "invite"), (r"^/passport", "passport"), (r"^/me$", "me"), (r"^/world", "world"), (r"^/nations", "nations"),
         (r"^/stats", "stats"), (r"^/transparency", "transparency")]

STEPS = [("Get your passport", "Register, choose your country and your city, town or village.", "/register"),
         ("Claim your test USDC", "Open the Wallet and take the free test money, so you can try buying.", "/wallet"),
         ("Say what you do", "Add your profession, skills, a photo and your qualifications, or upload your CV.", "/me"),
         ("Offer something", "Open Sell and list a service, a job, a product or an item, with photos and a price.", "/listings/new"),
         ("Buy something", "Find it in Buy and pay. The money waits in escrow until you receive what you paid for.", "/feed"),
         ("Take part", "Vote for your governor, join a group, read the newspaper.", "/menu")]
PURCHASE = ["You pay. The money leaves your wallet and waits in escrow. The seller cannot touch it yet.",
            "The seller delivers and marks the order as delivered, with a tracking number for parcels.",
            "You confirm and the seller is paid. If you do nothing for 7 days, the order is released by itself.",
            "If something is wrong, open a case. The seller can refund you, or three qualified reviewers decide."]
TOUR = [("", "Welcome to Econarca", "A short tour of the menu. It takes half a minute."),
        ("buy", "Buy", "Everything citizens offer, near you or anywhere."),
        ("sell", "Sell", "Offer your work, your products or things you no longer need."),
        ("orders", "Orders", "Follow what you bought and sold. Confirm, or open a dispute."),
        ("passport", "Passport", "Your identity and the doors to your country's institutions."),
        ("wallet", "Wallet", "This is your balance. Tap it to open the wallet."),
        ("menu", "Menu", "Every part of Econarca, with a line on what it is for. The guide is there too.")]


def help_for(path):
    for pattern, key in PAGES:
        if re.match(pattern, path):
            return BY_KEY[key]
    return None


def menu(user, here):
    """The sections with real addresses for this visitor. Entries that need an account or a country are left out when there is none."""
    code = (user or {}).get("nation_code") or here
    urls = dict(FIXED)
    if code:
        urls.update(country=f"/c/{code}", assembly=f"/c/{code}/assembly", paper=f"/c/{code}/paper", treasury=f"/c/{code}/treasury")
    if user:
        urls["profile"] = f"/profile/{user['id']}"
        if user.get("city") and code:
            urls["city"] = f"/c/{code}/city/{quote(user['city'])}"
    out = []
    for title, items in MENU:
        rows = [{"key": key, "name": name, "what": what, "url": urls[key]} for key, name, what, auth, _ in items if key in urls and (user or not auth)]
        if rows:
            out.append((title, rows))
    return out


# each institution in four lines: what it is for, who runs it, what a citizen can do there, what happens with the money
ABOUT = {
    "country": ("The home of your nation: its markets, institutions and people.",
                "The citizens. They elect a governor every month; nobody owns a country.",
                "Browse the five markets, open the institutions, meet businesses and groups, read the newspaper.",
                "A small tax on each sale goes to the country's treasury. Citizens decide how it is spent."),
    "assembly": ("Where the country is governed: elections, taxes and the official gazette.",
                 "The governor, elected for one month by the citizens, one vote each.",
                 "Vote, stand as a candidate, propose another citizen, and read every decision in the gazette.",
                 "The governor sets the tax on sales (services 1 to 5%, goods 0.5 to 2%) and the import duty (0 to 5%). The money goes to the treasury, never to the governor."),
    "treasury": ("The country's public money: every unit collected and every unit spent, in the open.",
                 "The citizens. Anyone proposes a use, the five most supported go forward, the governor and his council set the amounts, and all citizens vote on the distribution.",
                 "Propose a use (a grant to a business, public works, training and more), support proposals, vote on the distribution, and check every payment.",
                 "Seven purposes, from grants for businesses to community and culture. The governor and the council cannot receive money, and votes are weighted by standing so fake accounts count for nothing."),
    "court": ("Where a disagreement between a buyer and a seller is settled.",
              "Three qualified reviewers with a long, clean record for each case. Not by lot, not the operator, not the governor.",
              "If you are called, read both sides and vote. If you are in a dispute, state your case on the order.",
              "The disputed payment stays in escrow until the case is decided. Reviewers are not paid yet."),
    "customs": ("The border between countries: what each charges on goods bought from abroad.",
                "Each country's governor sets its import duty, between 0 and 5%.",
                "Compare duties and see how much each country sells to and buys from the others.",
                "The duty is paid by the buyer on top of the price and goes to the treasury of the buyer's country. Services cross borders free."),
    "paper": ("The country's notice board: notices, job offers, wanted ads and events.",
              "Any citizen can post, up to three notices a day. The gazette beside them is the official record.",
              "Post a notice, answer one by message, and follow what the government decided.",
              "Posting is free."),
    "stats": ("The public figures of the whole economy, the same for everyone.",
              "Nobody edits them: they are counted from the ledger and the orders.",
              "See how much is produced and traded, where, and how the countries compare.",
              "Every amount shown is test USDC during the pilot."),
    "city": ("Your city, town or village: its people, businesses and listings.",
             "A mayor elected every month, once three citizens live here.",
             "Find local businesses and neighbours, stand for mayor, vote.",
             "A city has no budget of its own yet; public money is held by the country's treasury."),
    "transparency": ("The proof that the money adds up.",
                     "The ledger itself: every payment is written twice, and the totals must match.",
                     "Check that the money issued equals the money held, and see any announced change of commission.",
                     "The platform commission (1.5 to 5% by market) pays for servers, development and support; 49% of the profit is shared with citizens through the contribution bonus."),
}


def about_for(path):
    for pattern, key in PAGES:
        if re.match(pattern, path):
            return {"key": key, "name": BY_KEY[key][0], "lines": ABOUT[key]} if key in ABOUT else None
    return None


# the page a visitor is on, for the sidebar mark and the "where am I" line: (group title, entry key, entry name, what it is for)
EXTRA_PAGES = [(r"^/market/", "feed"), (r"^/listing/", "feed"), (r"^/shop/\d+", "businesses"), (r"^/[a-z]{2}/[a-z0-9-]+$", "businesses"), (r"^/my/listings", "mylistings"),
               (r"^/listings/", "sell"), (r"^/messages", "messages"), (r"^/group/", "groups"), (r"^/firm", "shop"), (r"^/court", "court"), (r"^/me$", "me"), (r"^/me/", "me"),
               (r"^/profile/", "profile"), (r"^/c/[A-Za-z]{2}/city/", "city"), (r"^/world", "world")]
GROUP_OF = {key: title for title, items in MENU for key, *_ in items}


def where(path):
    """The menu entry a page belongs to, or None (home, sign-in, guide)."""
    key = None
    for pattern, k in PAGES + EXTRA_PAGES:
        if re.match(pattern, path):
            key = k
            break
    if not key:
        key = next((k for k, u in FIXED.items() if u == path), None)
    if not key or key not in BY_KEY:
        return None
    name, what = BY_KEY[key]
    return {"group": GROUP_OF.get(key, ""), "key": key, "name": name, "what": what}
