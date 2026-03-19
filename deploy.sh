#!/bin/bash
# ImmoBilgi Deploy Script
# Run as root on Ubuntu/Debian server: bash deploy.sh
set -e

APP_DIR="/opt/immobile-agent"
BACKEND_DIR="$APP_DIR/backend"
FRONTEND_DIR="$APP_DIR/frontend"

echo "=== ImmoBilgi Deploy Script ==="
echo "Target: $APP_DIR"
echo ""

# ─── 1. Install system dependencies ──────────────────────────────────────────
echo "[1/7] Installing system dependencies..."
apt-get update -q
apt-get install -y python3 python3-pip python3-venv git curl postgresql-client 2>/dev/null

# ─── 2. Find Supabase config ──────────────────────────────────────────────────
echo "[2/7] Looking for Supabase config..."

SUPABASE_DIR=""
for search_path in /home /opt /root /var; do
  found=$(find "$search_path" -name "docker-compose.yml" -path "*/supabase/*" 2>/dev/null | head -1 | xargs -I{} dirname {} 2>/dev/null || true)
  if [ -n "$found" ]; then
    SUPABASE_DIR="$found"
    echo "  Found docker-compose at: $SUPABASE_DIR"
    break
  fi
done

if [ -z "$SUPABASE_DIR" ]; then
  for search_path in /home /opt /root /var; do
    found=$(find "$search_path" -name ".env" -path "*/supabase*" 2>/dev/null | head -1 | xargs -I{} dirname {} 2>/dev/null || true)
    if [ -n "$found" ]; then
      SUPABASE_DIR="$found"
      echo "  Found .env at: $SUPABASE_DIR"
      break
    fi
  done
fi

ANON_KEY=""
SERVICE_KEY=""
DB_PASSWORD=""
JWT_SECRET=""

for ENV_FILE in \
  "$SUPABASE_DIR/.env" \
  "/opt/supabase/.env" \
  "/root/supabase/.env" \
  "/home/supabase/.env" \
  "/opt/supabase/docker/.env" \
  "/root/supabase/docker/.env"; do
  if [ -f "$ENV_FILE" ]; then
    echo "  Reading config from: $ENV_FILE"
    ANON_KEY=$(grep -E "^ANON_KEY=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | tr -d ' ' || true)
    SERVICE_KEY=$(grep -E "^SERVICE_ROLE_KEY=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | tr -d ' ' || true)
    DB_PASSWORD=$(grep -E "^POSTGRES_PASSWORD=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | tr -d ' ' || true)
    JWT_SECRET=$(grep -E "^JWT_SECRET=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | tr -d ' ' || true)
    break
  fi
done

if [ -z "$ANON_KEY" ]; then
  echo "  WARNING: Could not auto-detect Supabase keys."
  echo "  Please edit $BACKEND_DIR/.env manually after deploy."
fi

# ─── 3. Create app directory and copy files ───────────────────────────────────
echo "[3/7] Setting up application directory..."
mkdir -p "$BACKEND_DIR/scrapers" "$FRONTEND_DIR"

# Check if source files exist in /tmp
if [ -d "/tmp/immobile-agent/backend" ]; then
  echo "  Copying from /tmp/immobile-agent..."
  cp -r /tmp/immobile-agent/backend/* "$BACKEND_DIR/"
  cp -r /tmp/immobile-agent/frontend/* "$FRONTEND_DIR/"
else
  echo "  WARNING: Source files not found at /tmp/immobile-agent"
  echo "  Please manually copy your project files to:"
  echo "    Backend: $BACKEND_DIR/"
  echo "    Frontend: $FRONTEND_DIR/"
fi

# ─── 4. Write .env ────────────────────────────────────────────────────────────
echo "[4/7] Writing .env configuration..."

cat > "$BACKEND_DIR/.env" << EOF
SUPABASE_URL=http://localhost:8000
SUPABASE_ANON_KEY=${ANON_KEY}
SUPABASE_SERVICE_KEY=${SERVICE_KEY}
DATABASE_URL=postgresql://postgres:${DB_PASSWORD}@localhost:5432/postgres
APP_PORT=8080
EOF

echo "  .env written to $BACKEND_DIR/.env"
if [ -z "$SERVICE_KEY" ]; then
  echo "  ACTION REQUIRED: Edit $BACKEND_DIR/.env and fill in your Supabase keys!"
fi

# ─── 5. Python virtual environment + install ──────────────────────────────────
echo "[5/7] Setting up Python virtual environment..."
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --upgrade pip -q
"$APP_DIR/venv/bin/pip" install -r "$BACKEND_DIR/requirements.txt" -q
echo "  Python dependencies installed"

# Install Playwright browsers
echo "  Installing Playwright browsers..."
"$APP_DIR/venv/bin/python" -m playwright install chromium --with-deps 2>/dev/null || true

# ─── 6. Create database tables ───────────────────────────────────────────────
echo "[6/7] Creating database tables..."

if [ -n "$DB_PASSWORD" ]; then
  PGPASSWORD="$DB_PASSWORD" psql -h localhost -U postgres -d postgres << 'EOSQL'
-- Listings table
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
CREATE INDEX IF NOT EXISTS idx_listings_listing_type ON listings(listing_type);
CREATE INDEX IF NOT EXISTS idx_listings_first_seen ON listings(first_seen_at);

-- Search profiles table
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

-- Scrape logs table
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

-- Disable RLS for service role access
ALTER TABLE listings DISABLE ROW LEVEL SECURITY;
ALTER TABLE search_profiles DISABLE ROW LEVEL SECURITY;
ALTER TABLE scrape_logs DISABLE ROW LEVEL SECURITY;

-- Insert a default search profile if none exist
INSERT INTO search_profiles (name, listing_type, city, sites)
SELECT 'Berlin Kiralık', 'rent', 'Berlin', '{"immoscout24": true, "immowelt": true, "kleinanzeigen": true}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM search_profiles LIMIT 1);

SELECT 'Tables created successfully.' as status;
EOSQL
  echo "  Database tables ready"
else
  echo "  WARNING: DB_PASSWORD not found, skipping table creation."
  echo "  Run setup_db.sql manually in Supabase Studio."
fi

# ─── 7. Systemd service ───────────────────────────────────────────────────────
echo "[7/7] Configuring systemd service..."

cat > /etc/systemd/system/immobile-agent.service << EOF
[Unit]
Description=ImmoBilgi - Almanya Emlak Toplayici
After=network.target docker.service
Wants=docker.service

[Service]
Type=simple
User=root
WorkingDirectory=$BACKEND_DIR
ExecStart=$APP_DIR/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8080 --log-level info
Restart=always
RestartSec=10
EnvironmentFile=$BACKEND_DIR/.env
StandardOutput=journal
StandardError=journal
SyslogIdentifier=immobile-agent

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable immobile-agent
systemctl restart immobile-agent

# Wait for service to start
sleep 3

if systemctl is-active --quiet immobile-agent; then
  STATUS="RUNNING"
else
  STATUS="FAILED (check: journalctl -u immobile-agent -n 50)"
fi

echo ""
echo "╔══════════════════════════════════════════════════╗"
echo "║         KURULUM TAMAMLANDI - ImmoBilgi           ║"
echo "╠══════════════════════════════════════════════════╣"
echo "║ Uygulama: http://$(curl -s ifconfig.me 2>/dev/null || echo 'YOUR_SERVER_IP'):8080"
echo "║ API Docs: http://$(curl -s ifconfig.me 2>/dev/null || echo 'YOUR_SERVER_IP'):8080/docs"
echo "║ Servis:   $STATUS"
echo "╠══════════════════════════════════════════════════╣"
echo "║ Yararlı komutlar:                                ║"
echo "║   systemctl status immobile-agent                ║"
echo "║   journalctl -u immobile-agent -f                ║"
echo "║   systemctl restart immobile-agent               ║"
echo "╚══════════════════════════════════════════════════╝"

if [ -z "$SERVICE_KEY" ]; then
  echo ""
  echo "⚠️  ÖNEMLI: Supabase anahtarları bulunamadı!"
  echo "   $BACKEND_DIR/.env dosyasını düzenleyin:"
  echo "   nano $BACKEND_DIR/.env"
  echo "   Sonra: systemctl restart immobile-agent"
fi
