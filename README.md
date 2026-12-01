# Econarca

**A life simulation where the economy is real.** Play it at **https://econarca.com**

Demo video (5 min): https://youtu.be/rUcV172XHZ4

Econarca is a nation-building life sim, played mostly on phones. You get a passport, enter your real country and town, and live inside a working economy run by the players: you open a shop, sell real products and real services (web design, building work, farm produce, cleaning, programming), take jobs, pay taxes, vote, stand for the council, take disputes to a citizen court and watch your town's treasury grow or shrink.

The game is surviving a changing world: the players who survive and climb are the ones who offer better services and better products. Nothing is scripted: prices, taxes, governors and reputations all come from what citizens actually do.

Built for the **Starfield Labs Ultimate AI Game Hackathon** (Nov 2026 – Jan 2027). Development started on 29 Nov 2026.

## How to play

1. Open https://econarca.com on a phone or desktop. No download, no payment.
2. Pick your continent and country on the world map, then your town.
3. Create an account: you receive a passport, which is your profile and your entry to every institution.
4. Visit the town square, the market, the town hall, the treasury and the court.
5. Open a shop, list a product or a service, buy from other citizens, chat before a sale, leave reviews.
6. Stand for the council, propose other citizens, vote, and see where the town's taxes go.

Money in the pilot is **test USDC only**. No real money can be deposited or lost during the hackathon.

## What is in the game

- **Passport profile** that changes with your profession: a farmer gets a farm, a builder a building site.
- **Markets** for goods, services, local food, second-hand items and construction work, with escrow, cancellation, disputes, parcel tracking codes and automatic invoices.
- **Double-entry ledger**: every transfer sums to zero, and a public Transparency page proves it.
- **Nations and towns**: every country and locality on the planet, governors and councils elected by citizens, taxes within public bands, a treasury that publishes what it spends.
- **Citizen court** for disputes, **groups**, a **business directory**, **messenger** with contact requests, standing and public ranks.
- **76 interface languages**, chosen from the visitor's country.
- An original visual identity: "documents of a nation" (banknote wallet, passport, stamped vouchers, engraved seals per citizen and town).

## This repository

This is a **partial, read-only source showcase** for the judges. It contains the economy core, world and nation logic, the public page templates, styles, original artwork and translations.

Left out on purpose: the web server routes, admin console, identity checks (KYC), anti-spam and security modules, the crypto wallet module, deployment and server configuration, tests that use real accounts, demo citizens, and the private business model. No passwords, keys, user data or server addresses are in this repository.

The complete game runs at https://econarca.com, which is the playable build for judging.

### Stack

Python 3, FastAPI, Jinja2 templates, PostgreSQL, vanilla CSS and JavaScript (no front-end framework), Caddy with automatic HTTPS, on a Linux VPS in the EU.

### Reading the code

- `app/core.py`: ledger, wallets, fees and escrow (double-entry, every transfer balances).
- `app/world.py`, `app/places.py`, `app/buildworld.py`: continents, countries and localities.
- `app/gov.py`, `app/treasury.py`, `app/city.py`: elections, councils, taxes and public spending.
- `app/court.py`: disputes and the citizen court.
- `app/schema.sql`: database schema.
- `app/i18n.py`, `app/lang/`: the 76 languages.
- `app/templates/`, `app/static/`: pages, styles, artwork.

To browse it locally: `pip install -r requirements.txt`. The server entry point is not included, so the full game cannot be started from this repository; play it at econarca.com.

## How AI was used

| Tool | Model | What it did |
|---|---|---|
| Claude (Claude app and Claude Code, Anthropic) | Claude Opus | Planning, economy simulation, white paper, almost all code (back end, templates, CSS), tests, security review, server setup and deployment, translations of the interface into 76 languages, research on marketplace rules (escrow, seller holds). |
| Higgsfield | Higgsfield image models | The original ink engravings: chamber, treasury, court, registry, farm, building site, workshop, studio, street, markets and the pictures on demo listings. |

Flags, seals and icons are drawn as SVG in code, not generated. Everything was directed, reviewed and tested by the author.

## Author

Mircea Silviu Rusu, founder of [Qubitpage](https://qubitpage.com), Romania. Contact: support@econarca.com

## Licence

Copyright (c) 2026 Qubitpage. All rights reserved. The source is shared for hackathon judging and reading only. No permission is given to copy, run or redistribute it. The artwork is original and belongs to Qubitpage.
