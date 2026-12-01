"""The public documentation of Econarca: the white paper, the questions people ask (FAQ) and how to use every part, step by step.
Every sentence is a translation key, so each page reads in the visitor's language once its wave of translations is merged.
Facts here must match the code: fees come live from the settings, tax limits from gov.TAX_LIMITS."""

WHITEPAPER = [
    ("What Econarca is", [
        "Econarca is a marketplace and a citizens' nation in every country of the world.",
        "People offer services, work at an address, shop goods, second-hand items, local food, homes and vehicles, and buyers pay through escrow.",
        "Every country on Econarca is run by its own citizens: they elect a governor and a council every month, vote on how their treasury is spent and settle disputes through qualified reviewers.",
        "It is built and operated by Qubitpage. During the pilot every balance is test USDC: nothing costs or earns real money yet.",
    ]),
    ("The problems people face today", [
        "Finding honest work and honest customers is hard. Local tradespeople, farmers and small shops depend on large platforms that take high fees, hide the rules and can close an account without explanation.",
        "Buyers and sellers who do not know each other have no safe way to pay: one side always takes the risk of sending money or goods first.",
        "Paying across borders is slow and expensive, and many people have no bank account or card that works abroad.",
        "Fake reviews, fake accounts and unclear disputes make online trade feel unsafe.",
        "Citizens rarely see how public money is collected and spent, and have little say in it.",
    ]),
    ("What Econarca solves", [
        "Escrow for every order: the buyer's money waits in a neutral account and reaches the seller only when the buyer confirms, when the release time passes, or after a dispute decision.",
        "Low, public fees: a small commission is taken only from completed sales, and the rate of every market is shown before you buy or sell.",
        "One currency for everyone: prices and payments in USDC, a digital dollar, so a builder in Romania and a client in Brazil can trade without exchange offices.",
        "Fair disputes: first the two sides talk; then reviewers with a long clean record decide; high-value cases and appeals go to staff. Never by lot.",
        "Transparent public money: each country's small sales tax goes to its own treasury, and citizens decide how it is spent in public budget rounds that anyone can follow in the ledger.",
        "A share of the profit for the people who build it: 49% of the platform's profit is shared every month with citizens who bring real trade, country by country.",
    ]),
    ("How the economy works", [
        "Every payment is written twice in a double-entry ledger, so the total of all accounts always adds up. Anyone can check it on the Transparency page.",
        "When an order completes, the seller receives the price minus the platform commission and the country's tax.",
        "The platform commission pays for servers, development and support. What remains after costs is the profit.",
        "Accounts are kept country by country. 49% of each country's profit is shared only among that country's citizens; the operator keeps 51%.",
        "Your share depends on the commissions from citizens you introduced in your own country (their first 24 months) plus 70% of the commissions on your own sales, multiplied by loyalty, which grows from 1.0 to 2.0 over 24 months.",
        "Nobody takes more than 5% of a country's pool when there are many contributors; what a capped citizen cannot take goes to the others. Sign-ups alone earn nothing.",
    ]),
    ("How a country governs itself", [
        "Every month citizens elect a governor and a council of four. Anyone can stand, and anyone can propose another citizen, who appears on the list only after accepting.",
        "Votes count one per person: accounts registered from the same network count once together.",
        "The governor sets the country's taxes inside fixed limits: services 1 to 5%, goods 0.5 to 2%, import duty 0 to 5%. Changes apply to new orders only and are published in the gazette.",
        "The treasury is spent in budget rounds: citizens propose uses, the five with most support go forward, the governor and council set the amounts, and all citizens vote on the whole distribution.",
        "Treasury votes are weighted by standing, from 1.0 to 3.0, so fake accounts are worthless, and nobody can vote for their own benefit.",
    ]),
    ("Safety and technology", [
        "Econarca runs on its own dedicated servers, with Python (FastAPI) and a PostgreSQL database behind the Caddy web server.",
        "All connections use TLS 1.3 with hybrid post-quantum key exchange (X25519 with ML-KEM-768), so recorded traffic stays protected even against future quantum computers.",
        "The servers are reached only with Ed25519 keys over SSH that offers post-quantum key exchange first; passwords cannot be used to log in to them.",
        "Passwords are stored with scrypt at a high cost and never in readable form. Sign-in is locked after repeated wrong attempts, and a second step with an authenticator app can be turned on; administrators use it.",
        "Every form is protected against forgery, uploaded photos are re-encoded, and strict security headers stop the site from being framed or loading foreign scripts.",
        "Public fee rates, the ledger check and the statistics are open to everyone.",
    ]),
    ("Real USDC: the plan", [
        "Real USDC will be switched on once Econarca has enough citizens for it to make sense. Until then everything is test money.",
        "Then each citizen will have a personal wallet on Econarca. You top it up by sending USDC from your own wallet or an exchange, on one of the supported networks.",
        "You spend it on Econarca like today: the price goes into escrow and reaches the seller when the order completes.",
        "You can withdraw at any time to the USDC addresses you saved in your wallet. From there you can keep it, send it to anyone, or exchange it for local money at an exchange or with a card that accepts USDC, where that is allowed.",
        "Large escrows will be held in on-chain two-of-three accounts, identity checks will follow the law of each country, and Econarca will never ask for your private keys or recovery words.",
    ]),
]

FAQ = [
    ("Is Econarca safe?", "Payments wait in escrow until the order is done, every account balance is checked by a double-entry ledger, connections use post-quantum encryption, and disputes are decided by qualified reviewers or staff. During the pilot only test USDC is used, so no real money is at risk."),
    ("Is Econarca free?", "Joining, publishing and browsing are free. A small commission is taken only from completed sales; the rate of each market is public."),
    ("What is USDC?", "USDC is a digital dollar: one USDC is meant to be worth one US dollar. Econarca uses it so people in different countries can trade in one currency. In the pilot all USDC is test money."),
    ("How do I earn money on Econarca?", "Sell services, work, goods or items you no longer need; work for a company on Econarca; win treasury grants; and receive the monthly contribution bonus when you bring real trade to your country."),
    ("How does the monthly bonus work?", "Each month 49% of the platform's profit in your country is shared among its citizens by contribution: commissions on your own sales count at 70%, and commissions from citizens you introduced in your country count fully for their first 24 months. Loyalty raises your share up to twice over two years."),
    ("Why is profit shared country by country?", "So that what is earned in a country stays with the people who created it. A country with many members cannot take the share of a smaller one."),
    ("What fees will I pay?", "The buyer pays the listed price. The seller receives it minus the platform commission of the market and the country's tax. Both amounts are shown on every listing before you buy."),
    ("How is my money protected when I buy?", "Your payment waits in escrow. The seller gets it when you confirm delivery, when the release time passes without a complaint, or after a dispute decision."),
    ("What happens if something goes wrong with an order?", "Open a case from your order. The seller has three days to answer; if you do not agree, three qualified reviewers decide; you can appeal to staff with new facts."),
    ("Who runs my country on Econarca?", "Its citizens. Every month they elect a governor and a council of four, who set taxes within fixed limits and decide treasury amounts that all citizens then vote on."),
    ("Can I propose someone else for governor or council?", "Yes. In the Assembly, propose another citizen by their passport number or full name. They appear on the list only after they accept."),
    ("Can fake accounts win elections or votes?", "No. Votes count one per person, accounts from the same network count once together, and treasury votes need a 14-day-old account with real standing."),
    ("How do I sign in more safely?", "Turn on the second step in your account: after your password you enter a code from an authenticator app."),
    ("Does Econarca use post-quantum encryption?", "Yes. The website negotiates hybrid X25519 with ML-KEM-768 key exchange, and the servers' SSH offers post-quantum key exchange first."),
    ("What technology runs Econarca?", "Python with FastAPI, a PostgreSQL database with a double-entry ledger, and the Caddy web server on Ubuntu Linux servers."),
    ("Can I use Econarca in my language?", "Yes. Econarca is available in 77 languages and opens in your country's language; you can change it at the bottom of every page."),
    ("Can I trade with people in other countries?", "Yes. Services can be bought from anywhere. Goods from another country may carry the import duty set by the buyer's country, shown before you pay."),
    ("How will real USDC work?", "Real USDC will be switched on once Econarca has enough citizens for it to make sense. Then you top up your Econarca wallet from your own USDC wallet or an exchange, pay through escrow as today, and withdraw to your saved addresses whenever you want."),
    ("How can I spend real USDC outside Econarca?", "Withdraw it to your own wallet, then send it to anyone, keep it, or exchange it for local money at an exchange or with a card that accepts USDC, where the law allows."),
    ("Will Econarca ever ask for my private keys?", "Never. Econarca never asks for your private keys or recovery words."),
    ("Who is behind Econarca?", "Econarca is built and operated by Qubitpage. Contact: support@econarca.com."),
]

HOWTO = [
    ("Become a citizen", ["Press Become a citizen.", "Enter your name, email and a password, and choose your country and your city, town or village.", "Claim your free test USDC in the Wallet."]),
    ("Sell a service or a product", ["Open Sell.", "Choose the market, write a clear title and description, add photos and set your price.", "Publish. Your listing appears in your country's market and on your business page."]),
    ("Buy safely", ["Find what you need in the Market or the Businesses directory.", "Read the fees shown on the listing and press Buy.", "Your money waits in escrow. Confirm when you receive what you paid for."]),
    ("Open a business page", ["Open My business page and add your trade, city, services and photos.", "Add your company number to be checked and shown as a verified company.", "Invite your team to make it a company."]),
    ("Settle a problem", ["Open the order and choose Open a case.", "Say what was agreed and what went wrong, and add photos.", "Wait for the seller's answer; if you do not agree, ask for a decision."]),
    ("Vote and stand for office", ["Open the Assembly of your country.", "Vote for one governor and one council member; you can change your vote until the election closes.", "Stand as a candidate, or propose another citizen by passport number or name."]),
    ("Take part in the treasury", ["Open the Treasury.", "Propose a use: a grant for a business, public works, training or prizes, with the recipient and the amount.", "Support proposals you like and vote on the final distribution."]),
    ("Invite people and earn the bonus", ["Open Invite and copy your link.", "Share it with people in your country who sell real things.", "Each month you receive your share of your country's 49% pool, shown in your Wallet."]),
    ("Protect your account", ["Open your account settings.", "Turn on the second step and scan the code with an authenticator app.", "From then on, sign-in asks for the six-digit code after your password."]),
]


def keys():
    out = []
    for h, ps in WHITEPAPER:
        out += [h] + ps
    for q, a in FAQ:
        out += [q, a]
    for h, steps in HOWTO:
        out += [h] + steps
    return out
