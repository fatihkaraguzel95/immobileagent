import re
import logging
from datetime import datetime, timezone
from typing import Optional

import database
from scrapers.immoscout24 import ImmoScout24Scraper
from scrapers.immowelt import ImmoweltScraper
from scrapers.kleinanzeigen import KleinanzeigenScraper

logger = logging.getLogger(__name__)

# Postal code prefixes (3-5 digit prefixes) for German cities
# Used as fallback when city name not found in address
CITY_POSTAL_PREFIXES: dict[str, list[str]] = {
    "berlin":       ["10", "12", "13", "14"],
    "hamburg":      ["20", "21", "22"],
    "münchen":      ["80", "81"],
    "munich":       ["80", "81"],
    "frankfurt":    ["60", "61", "63", "65"],
    "köln":         ["50", "51"],
    "cologne":      ["50", "51"],
    "stuttgart":    ["70", "71"],
    "düsseldorf":   ["40"],
    "dusseldorf":   ["40"],
    "dortmund":     ["44"],
    "essen":        ["45"],
    "leipzig":      ["04"],
    "bremen":       ["28"],
    "dresden":      ["01"],
    "hannover":     ["30"],
    "nürnberg":     ["90"],
    "nuremberg":    ["90"],
    "duisburg":     ["47"],
    "bochum":       ["44"],
    "wuppertal":    ["42"],
    "bonn":         ["53"],
    "münster":      ["48"],
    "mannheim":     ["68"],
    "karlsruhe":    ["76"],
    "augsburg":     ["86"],
    "wiesbaden":    ["65"],
    "braunschweig": ["381"],
    "kiel":         ["24"],
    "chemnitz":     ["09"],
    "halle":        ["061", "062"],
    "magdeburg":    ["39"],
    "freiburg":     ["79"],
    "mainz":        ["55"],
    "lübeck":       ["23"],
    "erfurt":       ["99"],
    "rostock":      ["18"],
    "kassel":       ["34"],
    "potsdam":      ["14"],
    "heidelberg":   ["69"],
    "oldenburg":    ["26"],
}

SCRAPER_MAP = {
    "immoscout24": ("ImmobilienScout24", ImmoScout24Scraper),
    "immowelt": ("Immowelt", ImmoweltScraper),
    "kleinanzeigen": ("Kleinanzeigen", KleinanzeigenScraper),
}


class ScraperService:
    def __init__(self, profile: dict):
        self.profile = profile
        self.profile_id = str(profile.get("id", ""))
        self.criteria = {
            "type": profile.get("listing_type", "rent"),
            "city": profile.get("city", "Berlin"),
            "min_price": profile.get("min_price"),
            "max_price": profile.get("max_price"),
            "min_size": profile.get("min_size"),
            "max_size": profile.get("max_size"),
            "min_rooms": profile.get("min_rooms"),
            "max_rooms": profile.get("max_rooms"),
            "max_results": 100,
        }
        sites = profile.get("sites") or {}
        if isinstance(sites, str):
            import json
            try:
                sites = json.loads(sites)
            except Exception:
                sites = {}
        self.sites = sites

    def run(self) -> dict:
        total_found = 0
        total_new = 0

        # Remove any stale DB listings that don't belong to the profile city
        self._clean_stale_listings()

        for key, (name, ScraperClass) in SCRAPER_MAP.items():
            if not self.sites.get(key, True):
                continue

            log_id = self._start_log(name)

            try:
                scraper = ScraperClass(self.criteria)
                listings = scraper.scrape()
                found = len(listings)
                new_count = self._save_listings(listings)
                total_found += found
                total_new += new_count
                self._finish_log(log_id, found, new_count, "success")
                logger.info(f"[{name}] {found} ilan tarandı, {new_count} yeni")
            except Exception as e:
                logger.error(f"[{name}] Scraping hatası: {e}")
                self._finish_log(log_id, 0, 0, "error", str(e))

        return {"found": total_found, "new": total_new}

    def _passes_city_filter(self, address: str) -> bool:
        """Return True if address belongs to the profile's city."""
        city = self.criteria.get("city", "").strip()
        if not city:
            return True
        addr = (address or "").strip()
        if not addr:
            return True  # no address info → don't reject

        # 1. City name present in address (case-insensitive, umlaut-tolerant)
        city_lower = city.lower()
        addr_lower = addr.lower()
        if city_lower in addr_lower:
            return True
        # Also try umlaut variants (ü→ue etc.) in both directions
        def _de_norm(s: str) -> str:
            for a, b in [("ä","ae"),("ö","oe"),("ü","ue"),("ß","ss")]:
                s = s.replace(a, b)
            return s
        if _de_norm(city_lower) in _de_norm(addr_lower):
            return True

        # 2. Postal code prefix match
        prefixes = CITY_POSTAL_PREFIXES.get(city_lower) or CITY_POSTAL_PREFIXES.get(_de_norm(city_lower))
        if prefixes:
            plz_match = re.search(r"\b(\d{5})\b", addr)
            if plz_match:
                plz = plz_match.group(1)
                if any(plz.startswith(p) for p in prefixes):
                    return True
                # Postal code found but doesn't match → reject
                return False

        # No postal code in address, city name didn't match → reject
        return False

    def _clean_stale_listings(self):
        """Remove existing DB listings for this profile whose address doesn't contain the city name."""
        city = self.criteria.get("city", "").strip()
        if not city:
            return
        try:
            database.execute(
                """
                DELETE FROM listings
                WHERE profile_id = %s
                  AND address IS NOT NULL
                  AND address NOT ILIKE %s
                """,
                [self.profile_id, f"%{city}%"]
            )
        except Exception as e:
            logger.warning(f"Stale listing temizleme hatası: {e}")

    def _save_listings(self, listings: list) -> int:
        if not listings:
            return 0

        new_count = 0
        for listing in listings:
            d = listing if isinstance(listing, dict) else listing.__dict__
            url = d.get("url", "")
            if not url:
                continue

            # City filter: skip listings from wrong cities
            if not self._passes_city_filter(d.get("address", "")):
                logger.debug(f"Şehir filtresi reddetti: {d.get('address','')!r} (hedef: {self.criteria.get('city')})")
                continue

            try:
                imgs = d.get("images") or []
                database.execute(
                    """
                    INSERT INTO listings
                      (source, title, listing_type, price, price_unit, size, rooms,
                       building_year, address, city, url, description, profile_id, images)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (url) DO UPDATE SET
                      last_seen_at = NOW(),
                      is_active = TRUE,
                      price = EXCLUDED.price,
                      title = EXCLUDED.title,
                      images = CASE WHEN array_length(EXCLUDED.images, 1) > 0 THEN EXCLUDED.images ELSE listings.images END
                    """,
                    (
                        d.get("source"),
                        d.get("title"),
                        d.get("listing_type", "rent"),
                        d.get("price"),
                        d.get("price_unit", "€/Monat"),
                        d.get("size"),
                        d.get("rooms"),
                        d.get("building_year"),
                        d.get("address"),
                        self.criteria.get("city"),
                        url,
                        (d.get("description") or "")[:2000],
                        self.profile_id or None,
                        imgs,
                    )
                )
                # Check if it was a new insert (xmax = 0 means INSERT, > 0 means UPDATE)
                row = database.execute(
                    "SELECT xmax FROM listings WHERE url = %s", [url], fetch="one"
                )
                if row and str(row.get("xmax", "1")) == "0":
                    new_count += 1
            except Exception as e:
                logger.warning(f"Listing kaydetme hatası ({url[:60]}): {e}")

        return new_count

    def _start_log(self, source: str) -> Optional[str]:
        try:
            row = database.execute(
                "INSERT INTO scrape_logs (profile_id, source, status) VALUES (%s, %s, 'running') RETURNING id",
                [self.profile_id or None, source],
                fetch="one"
            )
            return str(row["id"]) if row else None
        except Exception as e:
            logger.warning(f"Log başlatma hatası: {e}")
            return None

    def _finish_log(self, log_id: Optional[str], found: int, new_count: int, status: str, error: str = None):
        if not log_id:
            return
        try:
            database.execute(
                """
                UPDATE scrape_logs SET
                  finished_at = NOW(), listings_found = %s,
                  listings_new = %s, status = %s, error = %s
                WHERE id = %s
                """,
                [found, new_count, status, error, log_id]
            )
        except Exception as e:
            logger.warning(f"Log güncelleme hatası: {e}")
