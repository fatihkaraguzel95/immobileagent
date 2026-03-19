import re
import logging
from typing import Optional
from .base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.kleinanzeigen.de"

# Kleinanzeigen city location IDs (verified via suchanfrage redirect)
CITY_LOCATION_IDS = {
    "berlin": 3331, "hamburg": 9409, "münchen": 6411, "munich": 6411,
    "frankfurt": 4292, "köln": 945, "cologne": 945, "stuttgart": 9280,
    "düsseldorf": 2068, "dusseldorf": 2068, "dortmund": 1085,
    "essen": 2027, "leipzig": 4233, "bremen": 1, "dresden": 3820,
    "hannover": 3155, "nürnberg": 6810, "nuremberg": 6810,
    "duisburg": 2131, "bochum": 1932, "wuppertal": 1561,
    "bonn": 1038, "münster": 929, "mannheim": 7971,
    "karlsruhe": 9186, "augsburg": 7518, "wiesbaden": 4897,
    "braunschweig": 2448, "kiel": 663, "chemnitz": 3869,
    "halle": 2409, "magdeburg": 2227, "freiburg": 9354,
    "mainz": 5315, "lübeck": 409, "erfurt": 3741,
    "rostock": 137, "kassel": 4922, "potsdam": 7958,
    "heidelberg": 9166, "oldenburg": 3108,
}

# City slug overrides (when URL slug differs from simple lowercase)
CITY_SLUG_OVERRIDES = {
    "frankfurt": "frankfurt-am-main",
    "freiburg": "freiburg-im-breisgau",
}


def _city_slug(city: str) -> str:
    s = city.lower()
    for a, b in [("ä","ae"),("ö","oe"),("ü","ue"),("ß","ss")]:
        s = s.replace(a, b)
    return re.sub(r"\s+", "-", s)


class KleinanzeigenScraper(BaseScraper):

    def build_url(self, page: int = 1) -> str:
        c = self.criteria
        city = c.get("city", "Berlin")
        city_key = city.lower()
        loc_id = CITY_LOCATION_IDS.get(city_key)
        city_slug_str = CITY_SLUG_OVERRIDES.get(city_key) or _city_slug(city)

        # Category: 203 = Wohnung mieten, 196 = Wohnung kaufen
        cat_id = 203 if c.get("type", "rent") == "rent" else 196

        # Build price/size/room filters for URL path
        filters = []
        if c.get("min_price") or c.get("max_price"):
            mn = int(c["min_price"]) if c.get("min_price") else ""
            mx = int(c["max_price"]) if c.get("max_price") else ""
            filters.append(f"preis:{mn}:{mx}")
        if c.get("min_size") or c.get("max_size"):
            mn = int(c["min_size"]) if c.get("min_size") else ""
            mx = int(c["max_size"]) if c.get("max_size") else ""
            filters.append(f"wohnflaeche:{mn}:{mx}")
        if c.get("min_rooms") or c.get("max_rooms"):
            mn = c["min_rooms"] if c.get("min_rooms") else ""
            mx = c["max_rooms"] if c.get("max_rooms") else ""
            filters.append(f"zimmer:{mn}:{mx}")

        filter_path = "/".join(filters)

        # Category+location combo: c{cat_id}l{loc_id}
        if loc_id:
            cat_loc = f"c{cat_id}l{loc_id}"
        else:
            cat_loc = f"c{cat_id}"

        action = "s-wohnung-mieten" if c.get("type", "rent") == "rent" else "s-wohnung-kaufen"
        parts = [action, city_slug_str]
        if filter_path:
            parts.append(filter_path)
        parts.append(cat_loc)
        if page > 1:
            parts.append(f"seite:{page}")

        return BASE_URL + "/" + "/".join(parts)

    def scrape(self) -> list:
        c = self.criteria
        results = []
        seen_urls = set()
        max_results = c.get("max_results", 30)
        cat_id = 203 if c.get("type", "rent") == "rent" else 196

        for page in range(1, 11):
            if len(results) >= max_results:
                break
            url = self.build_url(page)
            logger.info(f"Kleinanzeigen: sayfa {page}: {url}")
            soup = self.get(url)
            if not soup:
                break

            cards = (
                soup.select("#srchrslt-adtable article.aditem") or
                soup.select("article.aditem") or
                soup.select("li.ad-listitem article")
            )
            if not cards:
                logger.info(f"Kleinanzeigen: sayfa {page}'de kart yok")
                break

            for card in cards:
                if len(results) >= max_results:
                    break
                # Sadece doğru kategori: data-href'de -203- (kiralık) veya -196- (satılık)
                data_href = card.get("data-href", "")
                if not data_href or f"-{cat_id}-" not in data_href:
                    continue
                listing = self._parse_card(card)
                if listing and listing.get("url") and listing["url"] not in seen_urls:
                    seen_urls.add(listing["url"])
                    results.append(listing)

        logger.info(f"Kleinanzeigen: toplam {len(results)} ilan bulundu")
        return results

    def _parse_card(self, card) -> Optional[dict]:
        # URL & Title - use data-href or h2 a.ellipsis
        data_href = card.get("data-href", "")
        link_el = card.select_one("h2 a.ellipsis") or card.select_one("h2 a")
        if not link_el and not data_href:
            return None
        href = link_el.get("href", "") if link_el else data_href
        if not href:
            return None
        url = href if href.startswith("http") else BASE_URL + href
        title = link_el.get_text(strip=True) if link_el else ""

        # Price
        price_el = card.select_one(".aditem-main--middle--price-shipping--price")
        price_text = price_el.get_text(strip=True) if price_el else ""
        price = self.parse_price(price_text)

        # Description
        desc_el = card.select_one(".aditem-main--middle--description")
        description = desc_el.get_text(strip=True) if desc_el else ""

        # Size & rooms from tags paragraph (e.g. "70 m² · 3 Zi.")
        size = rooms = None
        tags_el = card.select_one(".aditem-main--middle--tags")
        if tags_el:
            for chunk in re.split(r"[·•|,]", tags_el.get_text(" ", strip=True)):
                chunk = chunk.strip()
                if "m²" in chunk and size is None:
                    size = self.parse_size(chunk)
                elif ("Zimmer" in chunk or "Zi." in chunk or "Zi " in chunk) and rooms is None:
                    rooms = self.parse_rooms(chunk)

        # Fallback: scan description
        if size is None:
            size = self.parse_size(description)
        if rooms is None:
            m = re.search(r"(\d[,.]?\d*)\s*[-\s]?[Zz]immer", description)
            if m:
                rooms = self.parse_rooms(m.group(0))

        # Building year from description
        year = self.parse_year(description)

        # Address
        addr_el = card.select_one(".aditem-main--top--left")
        address = addr_el.get_text(strip=True) if addr_el else self.criteria.get("city", "")

        # Image
        images = []
        img_el = (
            card.select_one(".imagebox img") or
            card.select_one(".aditem-image img") or
            card.select_one("figure img") or
            card.select_one("img[src*='img.kleinanzeigen']") or
            card.select_one("img[src*='i.ebayimg']")
        )
        if img_el:
            src = img_el.get("src") or img_el.get("data-src") or img_el.get("data-imgsrc") or ""
            if src and src.startswith("http"):
                images = [src]

        listing_type = self.criteria.get("type", "rent")
        return {
            "source": "Kleinanzeigen",
            "external_id": None,
            "title": title,
            "listing_type": listing_type,
            "price": price,
            "price_unit": "€/Monat" if listing_type == "rent" else "€",
            "size": size,
            "rooms": rooms,
            "building_year": year,
            "address": address,
            "city": self.criteria.get("city", ""),
            "url": url,
            "description": description[:500],
            "images": images,
        }
