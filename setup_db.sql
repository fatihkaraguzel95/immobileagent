-- ══════════════════════════════════════════════════════════════════════════════
-- ImmoBilgi - Database Schema
-- Run this in Supabase Studio SQL editor or via psql
-- ══════════════════════════════════════════════════════════════════════════════

-- ─── Listings table ───────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS listings (
  id              UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  source          TEXT NOT NULL,                          -- immoscout24 | immowelt | kleinanzeigen
  external_id     TEXT,                                   -- ID from source website
  title           TEXT,
  listing_type    TEXT DEFAULT 'rent',                    -- rent | buy
  price           DECIMAL,
  price_unit      TEXT DEFAULT '€/Monat',
  size            DECIMAL,                                -- m²
  rooms           DECIMAL,
  building_year   INTEGER,
  address         TEXT,
  city            TEXT,
  district        TEXT,
  url             TEXT UNIQUE NOT NULL,                   -- unique constraint for dedup
  description     TEXT,
  images          TEXT[] DEFAULT '{}',
  first_seen_at   TIMESTAMPTZ DEFAULT NOW(),
  last_seen_at    TIMESTAMPTZ DEFAULT NOW(),
  is_active       BOOLEAN DEFAULT TRUE,
  profile_id      UUID REFERENCES search_profiles(id) ON DELETE SET NULL
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_listings_price         ON listings(price);
CREATE INDEX IF NOT EXISTS idx_listings_city          ON listings(city);
CREATE INDEX IF NOT EXISTS idx_listings_source        ON listings(source);
CREATE INDEX IF NOT EXISTS idx_listings_listing_type  ON listings(listing_type);
CREATE INDEX IF NOT EXISTS idx_listings_first_seen    ON listings(first_seen_at DESC);
CREATE INDEX IF NOT EXISTS idx_listings_is_active     ON listings(is_active);
CREATE INDEX IF NOT EXISTS idx_listings_profile_id    ON listings(profile_id);
CREATE INDEX IF NOT EXISTS idx_listings_url           ON listings(url);

-- Composite index for common filter combination
CREATE INDEX IF NOT EXISTS idx_listings_type_city     ON listings(listing_type, city);
CREATE INDEX IF NOT EXISTS idx_listings_source_type   ON listings(source, listing_type);

-- ─── Search profiles table ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS search_profiles (
  id                  UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  name                TEXT NOT NULL,
  listing_type        TEXT DEFAULT 'rent',               -- rent | buy
  city                TEXT DEFAULT 'Berlin',
  min_price           DECIMAL,
  max_price           DECIMAL,
  min_size            DECIMAL,
  max_size            DECIMAL,
  min_rooms           DECIMAL,
  max_rooms           DECIMAL,
  min_building_year   INTEGER,
  max_building_year   INTEGER,
  sites               JSONB DEFAULT '{"immoscout24": true, "immowelt": true, "kleinanzeigen": true}'::jsonb,
  is_active           BOOLEAN DEFAULT TRUE,
  created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_profiles_is_active ON search_profiles(is_active);

-- ─── Scrape logs table ────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS scrape_logs (
  id              UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  profile_id      UUID REFERENCES search_profiles(id) ON DELETE SET NULL,
  source          TEXT NOT NULL,
  started_at      TIMESTAMPTZ DEFAULT NOW(),
  finished_at     TIMESTAMPTZ,
  listings_found  INTEGER DEFAULT 0,
  listings_new    INTEGER DEFAULT 0,
  status          TEXT DEFAULT 'running',  -- running | success | error
  error           TEXT
);

CREATE INDEX IF NOT EXISTS idx_logs_started_at  ON scrape_logs(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_logs_profile_id  ON scrape_logs(profile_id);
CREATE INDEX IF NOT EXISTS idx_logs_status      ON scrape_logs(status);

-- ─── Row Level Security ───────────────────────────────────────────────────────
-- Disable RLS so the service role key has full access without policy setup
ALTER TABLE listings       DISABLE ROW LEVEL SECURITY;
ALTER TABLE search_profiles DISABLE ROW LEVEL SECURITY;
ALTER TABLE scrape_logs    DISABLE ROW LEVEL SECURITY;

-- ─── Default data ─────────────────────────────────────────────────────────────
INSERT INTO search_profiles (name, listing_type, city, min_rooms, max_price, sites)
SELECT
  'Berlin Kiralık (2+ Oda)',
  'rent',
  'Berlin',
  2,
  1800,
  '{"immoscout24": true, "immowelt": true, "kleinanzeigen": true}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM search_profiles LIMIT 1);

-- ─── Useful views ─────────────────────────────────────────────────────────────

-- View: listings with price_per_sqm
CREATE OR REPLACE VIEW listings_enriched AS
SELECT
  *,
  CASE
    WHEN size > 0 AND price > 0 THEN ROUND(price / size, 2)
    ELSE NULL
  END AS price_per_sqm,
  EXTRACT(EPOCH FROM (NOW() - first_seen_at)) / 3600 AS hours_since_found
FROM listings
WHERE is_active = TRUE;

-- View: daily scrape summary
CREATE OR REPLACE VIEW scrape_summary AS
SELECT
  DATE(started_at)  AS scrape_date,
  source,
  COUNT(*)          AS total_runs,
  SUM(listings_found) AS total_found,
  SUM(listings_new)   AS total_new,
  COUNT(CASE WHEN status = 'error' THEN 1 END) AS errors
FROM scrape_logs
GROUP BY DATE(started_at), source
ORDER BY scrape_date DESC, source;

-- ─── Done ─────────────────────────────────────────────────────────────────────
SELECT 'ImmoBilgi schema created successfully!' AS status;
SELECT
  schemaname,
  tablename,
  pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
WHERE tablename IN ('listings', 'search_profiles', 'scrape_logs')
ORDER BY tablename;
