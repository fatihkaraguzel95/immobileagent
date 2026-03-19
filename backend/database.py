import os
import logging
import psycopg2
import psycopg2.pool
import psycopg2.extras
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:EkTuJUAvakTuJuRwC@localhost:5432/postgres"
)

_pool: psycopg2.pool.ThreadedConnectionPool = None


def init_pool():
    global _pool
    try:
        _pool = psycopg2.pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=10,
            dsn=DATABASE_URL,
            cursor_factory=psycopg2.extras.RealDictCursor,
        )
        logger.info("PostgreSQL connection pool initialized")
        return True
    except Exception as e:
        logger.error(f"Failed to initialize DB pool: {e}")
        return False


@contextmanager
def get_conn():
    global _pool
    if _pool is None:
        init_pool()
    if _pool is None:
        raise RuntimeError("Database pool not initialized")

    conn = _pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _pool.putconn(conn)


def execute(sql: str, params=None, fetch: str = None):
    """Execute SQL and optionally fetch results."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if fetch == "one":
                return cur.fetchone()
            elif fetch == "all":
                return cur.fetchall()
            elif fetch == "count":
                return cur.rowcount
            return None


def execute_many(sql: str, params_list: list):
    with get_conn() as conn:
        with conn.cursor() as cur:
            psycopg2.extras.execute_batch(cur, sql, params_list)


def init_tables():
    """Create tables if they don't exist."""
    sql = """
    CREATE TABLE IF NOT EXISTS listings (
        id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
        source TEXT NOT NULL,
        external_id TEXT,
        title TEXT,
        listing_type TEXT DEFAULT 'rent',
        price DECIMAL,
        price_unit TEXT DEFAULT '€/Monat',
        size DECIMAL,
        rooms DECIMAL,
        building_year INTEGER,
        address TEXT,
        city TEXT,
        district TEXT,
        url TEXT UNIQUE NOT NULL,
        description TEXT,
        images TEXT[] DEFAULT '{}',
        first_seen_at TIMESTAMPTZ DEFAULT NOW(),
        last_seen_at TIMESTAMPTZ DEFAULT NOW(),
        is_active BOOLEAN DEFAULT TRUE,
        profile_id UUID
    );

    CREATE INDEX IF NOT EXISTS idx_listings_price ON listings(price);
    CREATE INDEX IF NOT EXISTS idx_listings_city ON listings(city);
    CREATE INDEX IF NOT EXISTS idx_listings_source ON listings(source);
    CREATE INDEX IF NOT EXISTS idx_listings_type ON listings(listing_type);
    CREATE INDEX IF NOT EXISTS idx_listings_first_seen ON listings(first_seen_at DESC);
    CREATE INDEX IF NOT EXISTS idx_listings_active ON listings(is_active);

    CREATE TABLE IF NOT EXISTS search_profiles (
        id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
        name TEXT NOT NULL,
        listing_type TEXT DEFAULT 'rent',
        city TEXT DEFAULT 'Berlin',
        min_price DECIMAL,
        max_price DECIMAL,
        min_size DECIMAL,
        max_size DECIMAL,
        min_rooms DECIMAL,
        max_rooms DECIMAL,
        min_building_year INTEGER,
        max_building_year INTEGER,
        sites JSONB DEFAULT '{"immoscout24": true, "immowelt": true, "kleinanzeigen": true}'::jsonb,
        is_active BOOLEAN DEFAULT TRUE,
        created_at TIMESTAMPTZ DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS scrape_logs (
        id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
        profile_id UUID,
        source TEXT NOT NULL,
        started_at TIMESTAMPTZ DEFAULT NOW(),
        finished_at TIMESTAMPTZ,
        listings_found INTEGER DEFAULT 0,
        listings_new INTEGER DEFAULT 0,
        status TEXT DEFAULT 'running',
        error TEXT
    );

    CREATE TABLE IF NOT EXISTS listing_ratings (
        user_id TEXT NOT NULL,
        listing_id UUID NOT NULL,
        rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
        rated_at TIMESTAMPTZ DEFAULT NOW(),
        PRIMARY KEY (user_id, listing_id)
    );

    CREATE INDEX IF NOT EXISTS idx_ratings_user ON listing_ratings(user_id);
    CREATE INDEX IF NOT EXISTS idx_ratings_listing ON listing_ratings(listing_id);

    ALTER TABLE listings ADD COLUMN IF NOT EXISTS notes TEXT;
    ALTER TABLE listings ADD COLUMN IF NOT EXISTS price_override DECIMAL;

    INSERT INTO search_profiles (name, listing_type, city)
    SELECT 'Berlin Kiralık', 'rent', 'Berlin'
    WHERE NOT EXISTS (SELECT 1 FROM search_profiles LIMIT 1);
    """
    try:
        execute(sql)
        logger.info("Database tables initialized")
        return True
    except Exception as e:
        logger.error(f"Failed to initialize tables: {e}")
        return False


# Initialize on import
init_pool()
