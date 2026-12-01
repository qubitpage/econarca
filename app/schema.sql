CREATE TABLE IF NOT EXISTS nations (
  id SERIAL PRIMARY KEY, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  tax_services_bp INT NOT NULL DEFAULT 300 CHECK (tax_services_bp BETWEEN 100 AND 500),
  tax_goods_bp INT NOT NULL DEFAULT 100 CHECK (tax_goods_bp BETWEEN 50 AND 200),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS users (
  id SERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, pw_hash TEXT NOT NULL, display_name TEXT NOT NULL,
  nation_id INT NOT NULL REFERENCES nations(id), lang TEXT NOT NULL DEFAULT 'en', country TEXT NOT NULL DEFAULT '',
  bio TEXT NOT NULL DEFAULT '', skills TEXT NOT NULL DEFAULT '', referred_by INT REFERENCES users(id),
  faucet_used BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS qualifications (
  id SERIAL PRIMARY KEY, user_id INT NOT NULL REFERENCES users(id), title TEXT NOT NULL, issuer TEXT NOT NULL DEFAULT '',
  year INT, evidence_url TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'declared' CHECK (status IN ('declared','checked')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS accounts (
  id SERIAL PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('user','nation','platform','escrow','faucet')),
  owner_id INT NOT NULL DEFAULT 0, balance BIGINT NOT NULL DEFAULT 0,
  UNIQUE (kind, owner_id), CONSTRAINT no_overdraft CHECK (kind = 'faucet' OR balance >= 0));
CREATE TABLE IF NOT EXISTS txs (id BIGSERIAL PRIMARY KEY, kind TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS entries (
  id BIGSERIAL PRIMARY KEY, tx_id BIGINT NOT NULL REFERENCES txs(id), account_id INT NOT NULL REFERENCES accounts(id), amount BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS entries_account ON entries(account_id, id DESC);
CREATE TABLE IF NOT EXISTS listings (
  id SERIAL PRIMARY KEY, seller_id INT NOT NULL REFERENCES users(id),
  market TEXT NOT NULL CHECK (market IN ('remote','onsite','shop','personal','local')),
  title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', price BIGINT NOT NULL CHECK (price > 0),
  active BOOLEAN NOT NULL DEFAULT true, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS orders (
  id SERIAL PRIMARY KEY, listing_id INT NOT NULL REFERENCES listings(id), buyer_id INT NOT NULL REFERENCES users(id),
  seller_id INT NOT NULL REFERENCES users(id), market TEXT NOT NULL, title TEXT NOT NULL, price BIGINT NOT NULL,
  platform_fee BIGINT NOT NULL, nation_tax BIGINT NOT NULL, nation_id INT NOT NULL REFERENCES nations(id),
  status TEXT NOT NULL CHECK (status IN ('paid','delivered','completed','refunded','disputed')),
  tracking_carrier TEXT NOT NULL DEFAULT '', tracking_number TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
ALTER TABLE nations ADD COLUMN IF NOT EXISTS code TEXT UNIQUE;
ALTER TABLE nations ADD COLUMN IF NOT EXISTS continent TEXT NOT NULL DEFAULT '';
ALTER TABLE nations ADD COLUMN IF NOT EXISTS lang TEXT NOT NULL DEFAULT 'en';
ALTER TABLE nations ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS city TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS profession TEXT NOT NULL DEFAULT 'citizen';
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS audit (
  id BIGSERIAL PRIMARY KEY, admin_id INT REFERENCES users(id), action TEXT NOT NULL, target TEXT NOT NULL DEFAULT '',
  before JSONB, after JSONB, reason TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
INSERT INTO accounts (kind, owner_id) VALUES ('platform',0),('escrow',0),('faucet',0) ON CONFLICT (kind, owner_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS login_fails (id BIGSERIAL PRIMARY KEY, email TEXT NOT NULL, ip TEXT NOT NULL, at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS login_fails_at ON login_fails(at);
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_demo BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS seen_passport BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE nations ADD COLUMN IF NOT EXISTS governor_id INT REFERENCES users(id);
CREATE TABLE IF NOT EXISTS elections (
  id SERIAL PRIMARY KEY, nation_id INT NOT NULL REFERENCES nations(id), closes_at TIMESTAMPTZ NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')), winner_id INT REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE UNIQUE INDEX IF NOT EXISTS elections_one_open ON elections(nation_id) WHERE status='open';
CREATE TABLE IF NOT EXISTS candidates (
  id SERIAL PRIMARY KEY, election_id INT NOT NULL REFERENCES elections(id), user_id INT NOT NULL REFERENCES users(id),
  statement TEXT NOT NULL DEFAULT '', proposed_by INT REFERENCES users(id), accepted BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE (election_id, user_id));
CREATE TABLE IF NOT EXISTS votes (
  election_id INT NOT NULL REFERENCES elections(id), voter_id INT NOT NULL REFERENCES users(id),
  candidate_id INT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE, PRIMARY KEY (election_id, voter_id));
CREATE TABLE IF NOT EXISTS gazette (
  id BIGSERIAL PRIMARY KEY, nation_id INT NOT NULL REFERENCES nations(id), actor_id INT REFERENCES users(id),
  kind TEXT NOT NULL, body TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS gazette_nation ON gazette(nation_id, id DESC);
ALTER TABLE users ADD COLUMN IF NOT EXISTS photo TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS headline TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS socials JSONB NOT NULL DEFAULT '{}';
CREATE TABLE IF NOT EXISTS shops (
  id SERIAL PRIMARY KEY, owner_id INT NOT NULL UNIQUE REFERENCES users(id), name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'products' CHECK (kind IN ('products','services','both','food')),
  about TEXT NOT NULL DEFAULT '', photo TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
ALTER TABLE listings ADD COLUMN IF NOT EXISTS shop_id INT REFERENCES shops(id);
ALTER TABLE listings ADD COLUMN IF NOT EXISTS photo TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS listing_photos (id SERIAL PRIMARY KEY, listing_id INT NOT NULL REFERENCES listings(id), key TEXT NOT NULL, pos INT NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS listing_photos_l ON listing_photos(listing_id, pos);
CREATE TABLE IF NOT EXISTS likes (
  listing_id INT NOT NULL REFERENCES listings(id), user_id INT NOT NULL REFERENCES users(id),
  value SMALLINT NOT NULL CHECK (value IN (-1, 1)), PRIMARY KEY (listing_id, user_id));
CREATE TABLE IF NOT EXISTS reviews (
  id SERIAL PRIMARY KEY, order_id INT NOT NULL UNIQUE REFERENCES orders(id), listing_id INT NOT NULL REFERENCES listings(id),
  author_id INT NOT NULL REFERENCES users(id), seller_id INT NOT NULL REFERENCES users(id),
  rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5), body TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS reviews_seller ON reviews(seller_id, id DESC);
CREATE TABLE IF NOT EXISTS contacts (
  lo INT NOT NULL REFERENCES users(id), hi INT NOT NULL REFERENCES users(id), requested_by INT NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','blocked')), listing_id INT REFERENCES listings(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (lo, hi), CHECK (lo < hi));
CREATE TABLE IF NOT EXISTS messages (
  id BIGSERIAL PRIMARY KEY, lo INT NOT NULL, hi INT NOT NULL, sender_id INT NOT NULL REFERENCES users(id), body TEXT NOT NULL,
  seen BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS messages_pair ON messages(lo, hi, id);

ALTER TABLE listings ADD COLUMN IF NOT EXISTS deleted BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS disputed_by INT REFERENCES users(id);
ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_status_check;
ALTER TABLE orders ADD CONSTRAINT orders_status_check CHECK (status IN ('paid','delivered','completed','refunded','disputed','cancelled'));

ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_reply TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS jurors (
  order_id INT NOT NULL REFERENCES orders(id), user_id INT NOT NULL REFERENCES users(id),
  vote TEXT CHECK (vote IN ('refund','release')), reason TEXT NOT NULL DEFAULT '', voted_at TIMESTAMPTZ,
  drawn_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (order_id, user_id));
CREATE INDEX IF NOT EXISTS jurors_user ON jurors(user_id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended_reason TEXT NOT NULL DEFAULT '';

ALTER TABLE listings ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS costs (id SERIAL PRIMARY KEY, month DATE NOT NULL, label TEXT NOT NULL, amount BIGINT NOT NULL CHECK (amount > 0),
  created_by INT REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS bonus_runs (id SERIAL PRIMARY KEY, month DATE NOT NULL UNIQUE, income BIGINT NOT NULL, costs BIGINT NOT NULL, profit BIGINT NOT NULL,
  pool BIGINT NOT NULL, paid BIGINT NOT NULL, citizens INT NOT NULL, approved_by INT REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS bonus_payouts (run_id INT NOT NULL REFERENCES bonus_runs(id), user_id INT NOT NULL REFERENCES users(id), score BIGINT NOT NULL,
  amount BIGINT NOT NULL, PRIMARY KEY (run_id, user_id));

ALTER TABLE nations ADD COLUMN IF NOT EXISTS import_duty_bp INT NOT NULL DEFAULT 0 CHECK (import_duty_bp BETWEEN 0 AND 500);
ALTER TABLE orders ADD COLUMN IF NOT EXISTS import_duty BIGINT NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS buyer_nation_id INT REFERENCES nations(id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS deleted BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE listings ADD COLUMN IF NOT EXISTS stages JSONB NOT NULL DEFAULT '[]';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS stages JSONB NOT NULL DEFAULT '[]';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS released BIGINT NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS fee_released BIGINT NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS tax_released BIGINT NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS returned BIGINT NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS notices (
  id BIGSERIAL PRIMARY KEY, nation_id INT NOT NULL REFERENCES nations(id), author_id INT NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL CHECK (kind IN ('notice','job','wanted','event')), title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
  removed BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS notices_nation ON notices(nation_id, id DESC);
CREATE TABLE IF NOT EXISTS firms (
  id SERIAL PRIMARY KEY, founder_id INT NOT NULL REFERENCES users(id), nation_id INT NOT NULL REFERENCES nations(id), name TEXT NOT NULL,
  about TEXT NOT NULL DEFAULT '', closed BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS firm_members (
  firm_id INT NOT NULL REFERENCES firms(id), user_id INT NOT NULL REFERENCES users(id),
  role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('founder','member')), accepted BOOLEAN NOT NULL DEFAULT false,
  joined_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (firm_id, user_id));
CREATE UNIQUE INDEX IF NOT EXISTS firm_one_per_citizen ON firm_members(user_id) WHERE accepted;
ALTER TABLE listings ADD COLUMN IF NOT EXISTS firm_id INT REFERENCES firms(id);
CREATE TABLE IF NOT EXISTS mayors (nation_id INT NOT NULL REFERENCES nations(id), city TEXT NOT NULL, mayor_id INT REFERENCES users(id), PRIMARY KEY (nation_id, city));
CREATE TABLE IF NOT EXISTS city_elections (
  id SERIAL PRIMARY KEY, nation_id INT NOT NULL REFERENCES nations(id), city TEXT NOT NULL, closes_at TIMESTAMPTZ NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')), winner_id INT REFERENCES users(id));
CREATE UNIQUE INDEX IF NOT EXISTS city_elections_one_open ON city_elections(nation_id, city) WHERE status='open';
CREATE TABLE IF NOT EXISTS city_candidates (
  id SERIAL PRIMARY KEY, election_id INT NOT NULL REFERENCES city_elections(id), user_id INT NOT NULL REFERENCES users(id),
  statement TEXT NOT NULL DEFAULT '', UNIQUE (election_id, user_id));
CREATE TABLE IF NOT EXISTS city_votes (
  election_id INT NOT NULL REFERENCES city_elections(id), voter_id INT NOT NULL REFERENCES users(id),
  candidate_id INT NOT NULL REFERENCES city_candidates(id) ON DELETE CASCADE, PRIMARY KEY (election_id, voter_id));
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_secret TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_on BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_last BIGINT NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN IF NOT EXISTS reg_ip_hash TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS users_reg_ip ON users(reg_ip_hash) WHERE reg_ip_hash <> '';
CREATE TABLE IF NOT EXISTS places (
  id BIGINT PRIMARY KEY, cc TEXT NOT NULL, name TEXT NOT NULL, key TEXT NOT NULL, a1 TEXT NOT NULL DEFAULT '', a2 TEXT NOT NULL DEFAULT '',
  akey TEXT NOT NULL DEFAULT '', pop INT NOT NULL DEFAULT 0, lat REAL, lon REAL, alt TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS places_key ON places(cc, key text_pattern_ops);
CREATE INDEX IF NOT EXISTS places_big ON places(cc) WHERE alt <> '';
CREATE TABLE IF NOT EXISTS places_loaded (cc TEXT PRIMARY KEY, n INT NOT NULL, at TIMESTAMPTZ NOT NULL DEFAULT now());
ALTER TABLE users ADD COLUMN IF NOT EXISTS place_id BIGINT;
CREATE TABLE IF NOT EXISTS clubs (
  id SERIAL PRIMARY KEY, owner_id INT NOT NULL REFERENCES users(id), nation_id INT REFERENCES nations(id), name TEXT NOT NULL, about TEXT NOT NULL DEFAULT '',
  topic TEXT NOT NULL DEFAULT 'other', closed BOOLEAN NOT NULL DEFAULT false, deleted BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS club_members (
  club_id INT NOT NULL REFERENCES clubs(id), user_id INT NOT NULL REFERENCES users(id), role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('owner','member')),
  accepted BOOLEAN NOT NULL DEFAULT true, joined_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (club_id, user_id));
CREATE INDEX IF NOT EXISTS club_members_user ON club_members(user_id);
CREATE TABLE IF NOT EXISTS club_posts (
  id BIGSERIAL PRIMARY KEY, club_id INT NOT NULL REFERENCES clubs(id), author_id INT NOT NULL REFERENCES users(id), body TEXT NOT NULL DEFAULT '',
  photo TEXT NOT NULL DEFAULT '', removed BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS club_posts_club ON club_posts(club_id, id DESC);
CREATE TABLE IF NOT EXISTS club_comments (
  id BIGSERIAL PRIMARY KEY, post_id BIGINT NOT NULL REFERENCES club_posts(id), author_id INT NOT NULL REFERENCES users(id), body TEXT NOT NULL,
  removed BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS club_comments_post ON club_comments(post_id, id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS seen_tour BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE shops ADD COLUMN IF NOT EXISTS trade TEXT NOT NULL DEFAULT '';
ALTER TABLE shops ADD COLUMN IF NOT EXISTS services TEXT NOT NULL DEFAULT '';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS trade TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS listings_trade ON listings(trade) WHERE trade <> '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS index_profile BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS index_listings BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE shops ADD COLUMN IF NOT EXISTS indexable BOOLEAN NOT NULL DEFAULT true;
CREATE TABLE IF NOT EXISTS budget_items (
  id SERIAL PRIMARY KEY, nation_id INT NOT NULL REFERENCES nations(id), proposer_id INT NOT NULL REFERENCES users(id), category TEXT NOT NULL,
  amount BIGINT NOT NULL CHECK (amount > 0), recipient_id INT NOT NULL REFERENCES users(id), reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','paid','refused','lapsed','withdrawn')),
  closes_at TIMESTAMPTZ NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), decided_at TIMESTAMPTZ);
CREATE INDEX IF NOT EXISTS budget_items_nation ON budget_items(nation_id, id DESC);
CREATE TABLE IF NOT EXISTS budget_votes (item_id INT NOT NULL REFERENCES budget_items(id), voter_id INT NOT NULL REFERENCES users(id), yes BOOLEAN NOT NULL, PRIMARY KEY (item_id, voter_id));
ALTER TABLE users ADD COLUMN IF NOT EXISTS handle TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS users_handle ON users(handle) WHERE handle IS NOT NULL;
ALTER TABLE shops ADD COLUMN IF NOT EXISTS slug TEXT;
CREATE INDEX IF NOT EXISTS shops_slug ON shops(slug) WHERE slug IS NOT NULL;

-- v0.26: a fuller CV (work, education, languages) and availability for work
CREATE TABLE IF NOT EXISTS cv_items (
  id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id), kind TEXT NOT NULL CHECK (kind IN ('work','edu','lang')),
  title TEXT NOT NULL, org TEXT NOT NULL DEFAULT '', place TEXT NOT NULL DEFAULT '', start_year INT, end_year INT, body TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS cv_items_user ON cv_items(user_id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS open_to_work BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS work_note TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS show_cv BOOLEAN NOT NULL DEFAULT true;

-- v0.27: ranges of internet addresses by country (DB-IP Lite), for the first guess of a visitor's country
CREATE TABLE IF NOT EXISTS ip_ranges (start INET NOT NULL, stop INET NOT NULL, cc TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ip_ranges_start ON ip_ranges(start);

-- v0.28: the treasury spends through budget rounds: citizens propose, the most supported five go forward, the governor and the council
-- set the amounts, every citizen votes on the distribution (weighted by standing), and the passed distribution is paid through the ledger.
CREATE TABLE IF NOT EXISTS council (nation_id INT NOT NULL REFERENCES nations(id), user_id INT NOT NULL REFERENCES users(id), governor_id INT NOT NULL REFERENCES users(id),
  added_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (nation_id, user_id));
CREATE TABLE IF NOT EXISTS budget_rounds (
  id SERIAL PRIMARY KEY, nation_id INT NOT NULL REFERENCES nations(id), status TEXT NOT NULL DEFAULT 'proposals'
    CHECK (status IN ('proposals','allocation','vote','paid','refused','lapsed')),
  pot BIGINT NOT NULL DEFAULT 0, opened_at TIMESTAMPTZ NOT NULL DEFAULT now(), phase_ends TIMESTAMPTZ NOT NULL,
  allocated_by INT REFERENCES users(id), allocated_at TIMESTAMPTZ, auto_allocated BOOLEAN NOT NULL DEFAULT false,
  yes_w NUMERIC NOT NULL DEFAULT 0, no_w NUMERIC NOT NULL DEFAULT 0, voters INT NOT NULL DEFAULT 0, decided_at TIMESTAMPTZ, note TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS budget_rounds_live ON budget_rounds(nation_id) WHERE status IN ('proposals','allocation','vote');
CREATE TABLE IF NOT EXISTS round_uses (
  id SERIAL PRIMARY KEY, round_id INT NOT NULL REFERENCES budget_rounds(id), author_id INT NOT NULL REFERENCES users(id),
  purpose TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, beneficiary_id INT NOT NULL REFERENCES users(id), shop_id INT REFERENCES shops(id),
  asked BIGINT NOT NULL CHECK (asked > 0), support NUMERIC NOT NULL DEFAULT 0, supporters INT NOT NULL DEFAULT 0, finalist BOOLEAN NOT NULL DEFAULT false,
  allocated BIGINT NOT NULL DEFAULT 0, paid BOOLEAN NOT NULL DEFAULT false, withdrawn BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS round_uses_round ON round_uses(round_id);
CREATE TABLE IF NOT EXISTS round_support (use_id INT NOT NULL REFERENCES round_uses(id), user_id INT NOT NULL REFERENCES users(id), weight NUMERIC NOT NULL,
  PRIMARY KEY (use_id, user_id));
CREATE TABLE IF NOT EXISTS round_signs (round_id INT NOT NULL REFERENCES budget_rounds(id), user_id INT NOT NULL REFERENCES users(id), at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (round_id, user_id));
CREATE TABLE IF NOT EXISTS round_votes (round_id INT NOT NULL REFERENCES budget_rounds(id), user_id INT NOT NULL REFERENCES users(id), yes BOOLEAN NOT NULL,
  weight NUMERIC NOT NULL, at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (round_id, user_id));
UPDATE budget_items SET status='withdrawn', decided_at=now() WHERE status='open';      -- the governor-only proposals of v0.23 give way to budget rounds

-- v0.32: the town square, a feed of posts from citizens and businesses
CREATE TABLE IF NOT EXISTS posts (
  id BIGSERIAL PRIMARY KEY, nation_id INT NOT NULL REFERENCES nations(id), author_id INT NOT NULL REFERENCES users(id),
  shop_id INT REFERENCES shops(id), listing_id INT REFERENCES listings(id), body TEXT NOT NULL DEFAULT '', photo TEXT NOT NULL DEFAULT '',
  deleted BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS posts_nation ON posts(nation_id, id DESC) WHERE NOT deleted;
CREATE TABLE IF NOT EXISTS post_likes (post_id BIGINT NOT NULL REFERENCES posts(id), user_id INT NOT NULL REFERENCES users(id), PRIMARY KEY (post_id, user_id));
CREATE TABLE IF NOT EXISTS post_comments (id BIGSERIAL PRIMARY KEY, post_id BIGINT NOT NULL REFERENCES posts(id), author_id INT NOT NULL REFERENCES users(id),
  body TEXT NOT NULL, deleted BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS post_comments_post ON post_comments(post_id, id);
-- the council is elected by the citizens (29 Nov 2026), no longer appointed by the governor
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS office TEXT NOT NULL DEFAULT 'governor';
CREATE TABLE IF NOT EXISTS council_votes (
  election_id INT NOT NULL REFERENCES elections(id), voter_id INT NOT NULL REFERENCES users(id),
  candidate_id INT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE, PRIMARY KEY (election_id, voter_id));
ALTER TABLE council ALTER COLUMN governor_id DROP NOT NULL;
ALTER TABLE council ADD COLUMN IF NOT EXISTS votes INT NOT NULL DEFAULT 0;
-- the town square: reactions and edits (29 Nov 2026)
ALTER TABLE post_likes ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'like';
ALTER TABLE posts ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ;
ALTER TABLE post_comments ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ;
ALTER TABLE club_posts ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ;
ALTER TABLE club_comments ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ;
ALTER TABLE notices ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS posts_author_time ON posts(author_id, created_at DESC);
CREATE INDEX IF NOT EXISTS post_comments_author_time ON post_comments(author_id, created_at DESC);
-- houses, apartments and vehicles markets; every listing has a city; extra details per market (29 Nov 2026)
ALTER TABLE listings DROP CONSTRAINT IF EXISTS listings_market_check;
ALTER TABLE listings ADD CONSTRAINT listings_market_check CHECK (market IN ('remote','onsite','shop','personal','local','property','vehicles'));
ALTER TABLE listings ADD COLUMN IF NOT EXISTS city TEXT NOT NULL DEFAULT '';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS place_id INT;
ALTER TABLE listings ADD COLUMN IF NOT EXISTS attrs JSONB NOT NULL DEFAULT '{}';
CREATE INDEX IF NOT EXISTS listings_city ON listings(lower(city));
UPDATE listings l SET city=u.city FROM users u WHERE u.id=l.seller_id AND l.city='' AND u.city<>'';
ALTER TABLE club_posts ADD COLUMN IF NOT EXISTS listing_id INT REFERENCES listings(id);
-- resolution centre (29 Nov 2026): evidence, stages, qualified reviewers
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_kind TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_stage TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_deadline TIMESTAMPTZ;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_opened TIMESTAMPTZ;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_decision TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_loser INT REFERENCES users(id);
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_agreed TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS dispute_asked TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS offer_snapshot JSONB NOT NULL DEFAULT '{}';
UPDATE orders SET dispute_stage='staff' WHERE status='disputed' AND dispute_stage='';
ALTER TABLE users ADD COLUMN IF NOT EXISTS reviewer_since TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS case_events (
  id BIGSERIAL PRIMARY KEY, order_id INT NOT NULL REFERENCES orders(id), author_id INT REFERENCES users(id), role TEXT NOT NULL,
  kind TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', amount BIGINT, files JSONB NOT NULL DEFAULT '[]', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS case_events_order ON case_events(order_id, id);
ALTER TABLE jurors DROP CONSTRAINT IF EXISTS jurors_vote_check;
ALTER TABLE jurors ADD CONSTRAINT jurors_vote_check CHECK (vote IN ('refund','release','split'));
-- business legal data checked against public registers (29 Nov 2026)
ALTER TABLE shops ADD COLUMN IF NOT EXISTS legal_name TEXT NOT NULL DEFAULT '';
ALTER TABLE shops ADD COLUMN IF NOT EXISTS company_no TEXT NOT NULL DEFAULT '';
ALTER TABLE shops ADD COLUMN IF NOT EXISTS vat_no TEXT NOT NULL DEFAULT '';
ALTER TABLE shops ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ;
ALTER TABLE shops ADD COLUMN IF NOT EXISTS verified_source TEXT NOT NULL DEFAULT '';
ALTER TABLE shops ADD COLUMN IF NOT EXISTS verified_name TEXT NOT NULL DEFAULT '';
ALTER TABLE shops ADD COLUMN IF NOT EXISTS verified_address TEXT NOT NULL DEFAULT '';
ALTER TABLE shops ADD COLUMN IF NOT EXISTS verify_note TEXT NOT NULL DEFAULT '';CREATE TABLE IF NOT EXISTS usdc_addresses (id SERIAL PRIMARY KEY, user_id INT NOT NULL REFERENCES users(id), network TEXT NOT NULL, address TEXT NOT NULL, label TEXT NOT NULL DEFAULT '', removed BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());

-- v0.98 account safety: email confirmation, password reset, optional authenticator for everyone, contact page
-- existing accounts count as confirmed (default true); new registrations are created with email_ok=false
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_ok BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE users ADD COLUMN IF NOT EXISTS pw_epoch INT NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS email_tokens (
  id BIGSERIAL PRIMARY KEY, user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE, kind TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE, expires_at TIMESTAMPTZ NOT NULL, used_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS email_tokens_user ON email_tokens(user_id, kind, created_at);
CREATE TABLE IF NOT EXISTS mail_log (
  id BIGSERIAL PRIMARY KEY, to_addr TEXT NOT NULL, subject TEXT NOT NULL, kind TEXT NOT NULL DEFAULT '', ok BOOLEAN NOT NULL,
  error TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS bug_reports (
  id BIGSERIAL PRIMARY KEY, user_id INT REFERENCES users(id) ON DELETE SET NULL, email TEXT NOT NULL, kind TEXT NOT NULL,
  page TEXT NOT NULL DEFAULT '', body TEXT NOT NULL, photos TEXT[] NOT NULL DEFAULT '{}', ip_hash TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'new', note TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
-- v0.99.1: one business page per seller; a company is a business page with a team; a listing can stay off the market and live only on the page
ALTER TABLE shops ADD COLUMN IF NOT EXISTS firm_id INT REFERENCES firms(id);
ALTER TABLE listings ADD COLUMN IF NOT EXISTS in_feed BOOLEAN NOT NULL DEFAULT true;
UPDATE shops s SET firm_id=f.id FROM firms f WHERE f.founder_id=s.owner_id AND NOT f.closed AND s.firm_id IS NULL;
INSERT INTO shops(owner_id, name, about, kind, firm_id) SELECT f.founder_id, f.name, f.about, 'both', f.id FROM firms f
  WHERE NOT f.closed AND NOT EXISTS (SELECT 1 FROM shops s WHERE s.owner_id=f.founder_id) ON CONFLICT (owner_id) DO NOTHING;
-- v0.101: messenger: edit and delete own messages, block and unblock (who blocked is recorded)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ;
ALTER TABLE messages ADD COLUMN IF NOT EXISTS deleted BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE contacts ADD COLUMN IF NOT EXISTS blocked_by INT REFERENCES users(id);
UPDATE contacts SET blocked_by = CASE WHEN requested_by=lo THEN hi ELSE lo END WHERE status='blocked' AND blocked_by IS NULL;

ALTER TABLE gazette ADD COLUMN IF NOT EXISTS tkey TEXT NOT NULL DEFAULT '';
ALTER TABLE gazette ADD COLUMN IF NOT EXISTS targs JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE IF NOT EXISTS jurors_out (order_id INT NOT NULL REFERENCES orders(id), user_id INT NOT NULL REFERENCES users(id), at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (order_id, user_id));
ALTER TABLE bonus_payouts ADD COLUMN IF NOT EXISTS nation_id INT REFERENCES nations(id);
CREATE TABLE IF NOT EXISTS bonus_countries (run_id INT NOT NULL REFERENCES bonus_runs(id), nation_id INT NOT NULL REFERENCES nations(id), income BIGINT NOT NULL,
  costs BIGINT NOT NULL, profit BIGINT NOT NULL, pool BIGINT NOT NULL, paid BIGINT NOT NULL, citizens INT NOT NULL, PRIMARY KEY (run_id, nation_id));
ALTER TABLE users ADD COLUMN IF NOT EXISTS admin_sections TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS admin_title TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS security_events (id BIGSERIAL PRIMARY KEY, kind TEXT NOT NULL, ip TEXT NOT NULL DEFAULT '', path TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT '', at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS security_events_at ON security_events(at);
-- listings at scale (G5-G10) and real USDC (G2-G3)
ALTER TABLE listings ADD COLUMN IF NOT EXISTS sku TEXT NOT NULL DEFAULT '';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS stock INT;
ALTER TABLE listings ADD COLUMN IF NOT EXISTS cond TEXT NOT NULL DEFAULT '';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS ext_id TEXT NOT NULL DEFAULT '';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT '';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS photos JSONB NOT NULL DEFAULT '[]';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS variants JSONB NOT NULL DEFAULT '[]';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'test';
ALTER TABLE listings ADD COLUMN IF NOT EXISTS feed_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS shop_cats (id SERIAL PRIMARY KEY, owner_id INT NOT NULL REFERENCES users(id), name TEXT NOT NULL, parent_id INT REFERENCES shop_cats(id) ON DELETE SET NULL,
  pos INT NOT NULL DEFAULT 0, UNIQUE (owner_id, name));
ALTER TABLE listings ADD COLUMN IF NOT EXISTS shop_cat_id INT REFERENCES shop_cats(id) ON DELETE SET NULL;
CREATE TABLE IF NOT EXISTS shop_templates (id SERIAL PRIMARY KEY, owner_id INT NOT NULL REFERENCES users(id), name TEXT NOT NULL, market TEXT NOT NULL DEFAULT 'shop',
  category TEXT NOT NULL DEFAULT '', fields JSONB NOT NULL DEFAULT '[]', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS imports (id SERIAL PRIMARY KEY, user_id INT NOT NULL REFERENCES users(id), file TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
  rows INT NOT NULL DEFAULT 0, created INT NOT NULL DEFAULT 0, updated INT NOT NULL DEFAULT 0, failed INT NOT NULL DEFAULT 0, report JSONB NOT NULL DEFAULT '[]',
  at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS chain_tx (id BIGSERIAL PRIMARY KEY, kind TEXT NOT NULL, user_id INT REFERENCES users(id), order_id INT REFERENCES orders(id), network TEXT NOT NULL,
  tx_hash TEXT NOT NULL DEFAULT '', from_addr TEXT NOT NULL DEFAULT '', to_addr TEXT NOT NULL DEFAULT '', amount BIGINT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
  confirmations INT NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '', at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS listings_seller_live ON listings(seller_id, id DESC) WHERE active AND NOT deleted;
CREATE INDEX IF NOT EXISTS listings_ext ON listings(seller_id, ext_id) WHERE ext_id <> '';
CREATE INDEX IF NOT EXISTS listings_sku ON listings(seller_id, sku) WHERE sku <> '';
CREATE INDEX IF NOT EXISTS listings_feed_day ON listings(seller_id, feed_at) WHERE feed_at IS NOT NULL;
ALTER TABLE imports ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'preview';
ALTER TABLE imports ADD COLUMN IF NOT EXISTS heads JSONB NOT NULL DEFAULT '[]';
ALTER TABLE imports ADD COLUMN IF NOT EXISTS mapping JSONB NOT NULL DEFAULT '{}';
ALTER TABLE imports ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'test';
ALTER TABLE accounts DROP CONSTRAINT IF EXISTS accounts_kind_check;
ALTER TABLE accounts ADD CONSTRAINT accounts_kind_check CHECK (kind IN ('user','nation','platform','escrow','faucet','user_usdc','nation_usdc','platform_usdc','escrow_usdc','netfee_usdc','chain'));
ALTER TABLE accounts DROP CONSTRAINT IF EXISTS no_overdraft;
ALTER TABLE accounts ADD CONSTRAINT no_overdraft CHECK (kind IN ('faucet','chain') OR balance >= 0);
ALTER TABLE chain_tx ADD COLUMN IF NOT EXISTS log_index INT NOT NULL DEFAULT -1;
ALTER TABLE chain_tx ADD COLUMN IF NOT EXISTS block BIGINT;
CREATE UNIQUE INDEX IF NOT EXISTS chain_tx_log ON chain_tx(network, tx_hash, log_index) WHERE tx_hash <> '' AND log_index >= 0;
ALTER TABLE users ADD COLUMN IF NOT EXISTS money_mode TEXT NOT NULL DEFAULT 'test';

-- v0.118: completion time of each order (the 49% bonus counts a sale from the day it completed, after a 30-day hold), bonus runs per money
ALTER TABLE orders ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ;
UPDATE orders SET completed_at = updated_at WHERE status = 'completed' AND completed_at IS NULL;
CREATE OR REPLACE FUNCTION orders_completed_at() RETURNS trigger AS $$
BEGIN
  IF NEW.status = 'completed' THEN
    IF TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'completed' OR NEW.completed_at IS NULL THEN NEW.completed_at := COALESCE(NEW.completed_at, now()); END IF;
  ELSE
    NEW.completed_at := NULL;
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS orders_completed_at ON orders;
CREATE TRIGGER orders_completed_at BEFORE INSERT OR UPDATE ON orders FOR EACH ROW EXECUTE FUNCTION orders_completed_at();
CREATE INDEX IF NOT EXISTS orders_completed ON orders(completed_at) WHERE status = 'completed';
CREATE INDEX IF NOT EXISTS orders_held ON orders(created_at) WHERE status IN ('paid','delivered','disputed');
ALTER TABLE bonus_runs ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'test';
ALTER TABLE bonus_runs DROP CONSTRAINT IF EXISTS bonus_runs_month_key;
CREATE UNIQUE INDEX IF NOT EXISTS bonus_runs_month_cur ON bonus_runs(month, currency);
ALTER TABLE costs ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'test';
-- v0.119: the owner sets the contributors' percent; each payout is approved by hand; single citizens can be held back from a month
ALTER TABLE bonus_runs ADD COLUMN IF NOT EXISTS pool_pct INT NOT NULL DEFAULT 49;
CREATE TABLE IF NOT EXISTS bonus_holds (month DATE NOT NULL, currency TEXT NOT NULL, user_id INT NOT NULL REFERENCES users(id), reason TEXT NOT NULL DEFAULT '',
  by_id INT REFERENCES users(id), at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (month, currency, user_id));
-- v0.119: each citizen can have a personal USDC address (derived on the server from one seed); network fees are charged to the citizen
ALTER TABLE users ADD COLUMN IF NOT EXISTS usdc_deposit_addr TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS users_deposit_addr ON users(lower(usdc_deposit_addr)) WHERE usdc_deposit_addr IS NOT NULL;
ALTER TABLE chain_tx ADD COLUMN IF NOT EXISTS fee BIGINT NOT NULL DEFAULT 0;
-- v0.120: rolling site_notices at the top of the site, written by the owner in admin
CREATE TABLE IF NOT EXISTS site_notices (id SERIAL PRIMARY KEY, body TEXT NOT NULL, bodies JSONB NOT NULL DEFAULT '{}', url TEXT NOT NULL DEFAULT '',
  active BOOLEAN NOT NULL DEFAULT true, sort INT NOT NULL DEFAULT 0, ends_at TIMESTAMPTZ, by_id INT REFERENCES users(id), at TIMESTAMPTZ NOT NULL DEFAULT now());
INSERT INTO site_notices(body, url, sort) SELECT 'Spam emails about web services, SEO or marketing are blacklisted and reported automatically. Want to prove your skills? Become a citizen, bring real people who trade, and earn commissions.', '/contact', 0
  WHERE NOT EXISTS (SELECT 1 FROM site_notices);
-- v0.120: identity check (KYC). Unverified accounts post on common pages only once every two days.
ALTER TABLE users ADD COLUMN IF NOT EXISTS kyc_status TEXT NOT NULL DEFAULT 'none';
ALTER TABLE users ADD COLUMN IF NOT EXISTS kyc_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS kyc_docs (id SERIAL PRIMARY KEY, user_id INT NOT NULL REFERENCES users(id), kind TEXT NOT NULL, legal_name TEXT NOT NULL,
  doc_type TEXT NOT NULL DEFAULT '', company_no TEXT NOT NULL DEFAULT '', photos TEXT[] NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'pending',
  reason TEXT NOT NULL DEFAULT '', by_id INT REFERENCES users(id), decided_at TIMESTAMPTZ, purged BOOLEAN NOT NULL DEFAULT false, at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS kyc_docs_status ON kyc_docs(status, at);
-- v0.121: sale money waits 14 days (new sellers) or 7 days before it can be withdrawn; the owner can hold one seller longer
ALTER TABLE users ADD COLUMN IF NOT EXISTS payout_hold_until TIMESTAMPTZ;
-- v0.121: the seller moves a parcel order through its steps; live tracking marks it delivered automatically
ALTER TABLE orders ADD COLUMN IF NOT EXISTS ship_status TEXT NOT NULL DEFAULT 'pending';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS shipped_at TIMESTAMPTZ;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS track_state TEXT NOT NULL DEFAULT '';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS track_checked TIMESTAMPTZ;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS track_source TEXT NOT NULL DEFAULT '';
-- v0.121: automatic invoices for business sales, with the USDC rate in both parties' currencies at the moment of the sale
ALTER TABLE users ADD COLUMN IF NOT EXISTS bill_name TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS bill_address TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS bill_tax_id TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS invoices (id SERIAL PRIMARY KEY, order_id INT UNIQUE NOT NULL REFERENCES orders(id), seller_id INT NOT NULL REFERENCES users(id),
  buyer_id INT NOT NULL REFERENCES users(id), number TEXT NOT NULL, kind TEXT NOT NULL, currency TEXT NOT NULL, amount BIGINT NOT NULL,
  seller JSONB NOT NULL, buyer JSONB NOT NULL, lines JSONB NOT NULL, rates JSONB NOT NULL, issued_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS invoices_seller ON invoices(seller_id, id DESC);
CREATE INDEX IF NOT EXISTS invoices_buyer ON invoices(buyer_id, id DESC);
