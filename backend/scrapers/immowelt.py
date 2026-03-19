import re
import logging
from typing import Optional
from .base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.immowelt.de"


def _city_slug(city: str) -> str:
    s = city.lower()
    for a, b in [("ä","ae"),("ö","oe"),("ü","ue"),("ß","ss")]:
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9-]", "-", s)
    return re.sub(r"-+", "-", s).strip("-")


class ImmoweltScraper(BaseScraper):

    def scrape(self) -> list:
        results = self._scrape_playwright()
        if results:
            return results
        logger.info("Immowelt: Playwright başarısız, alternatif deneniyor...")
        return []

    def _build_url(self, page: int = 1) -> str:
        c = self.criteria
        city = _city_slug(c.get("city", "berlin"))
        action = "wohnungen/mieten" if c.get("type", "rent") == "rent" else "wohnungen/kaufen"
        url = f"{BASE_URL}/suche/{city}/{action}"
        if page > 1:
            url += f"?page={page}"
        return url

    def _scrape_playwright(self) -> list:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.info("Immowelt: Playwright yüklü değil")
            return []

        results = []
        seen_urls = set()
        max_results = self.criteria.get("max_results", 30)
        listing_type = self.criteria.get("type", "rent")

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"]
                )
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    viewport={"width": 1280, "height": 800},
                    locale="de-DE",
                    timezone_id="Europe/Berlin",
                )
                page = context.new_page()

                for pg_num in range(1, 6):
                    if len(results) >= max_results:
                        break

                    url = self._build_url(pg_num)
                    logger.info(f"Immowelt Playwright: sayfa {pg_num}: {url}")

                    try:
                        page.goto(url, wait_until="networkidle", timeout=35000)
                        page.wait_for_timeout(2000)

                        # Accept cookies
                        try:
                            page.click("#uc-btn-accept-banner", timeout=3000)
                            page.wait_for_timeout(1000)
                        except Exception:
                            pass

                        # Wait for listing cards
                        try:
                            page.wait_for_selector('[data-testid^="classified-card-mfe-"]', timeout=8000)
                        except Exception:
                            pass

                        from bs4 import BeautifulSoup
                        soup = BeautifulSoup(page.content(), "lxml")

                        cards = soup.select('[data-testid^="classified-card-mfe-"]')
                        logger.info(f"Immowelt Playwright: sayfa {pg_num}'de {len(cards)} kart, URL={page.url}")

                        if not cards:
                            break

                        for card in cards:
                            if len(results) >= max_results:
                                break
                            listing = self._parse_card(card, listing_type)
                            if listing and listing.get("url") and listing["url"] not in seen_urls:
                                seen_urls.add(listing["url"])
                                results.append(listing)

                    except Exception as e:
                        logger.warning(f"Immowelt Playwright sayfa hatası: {e}")
                        break

                browser.close()

        except Exception as e:
            logger.error(f"Immowelt Playwright hatası: {e}")

        logger.info(f"Immowelt Playwright: toplam {len(results)} ilan")
        return results

    def _parse_card(self, card, listing_type: str) -> Optional[dict]:
        # URL from covering link
        link = card.select_one('a[data-testid="card-mfe-covering-link-testid"]')
        if not link:
            return None
        href = link.get("href", "")
        if not href:
            return None
        url = href if href.startswith("http") else BASE_URL + href
        # Clean tracking params but keep expose ID
        url = re.sub(r'\?.*$', '', url)

        # Expose ID
        id_match = re.search(r'/expose/([a-f0-9-]+)', url)
        external_id = id_match.group(1) if id_match else None

        # Title from link title attribute: "Wohnung zur Miete - Berlin - 1.190 € - 2 Zimmer, 51,7 m², 3. Geschoss"
        title_attr = link.get("title", "")
        title = title_attr if title_attr else None

        # Price from dedicated element
        price_el = card.select_one('[data-testid="cardmfe-price-testid"]')
        price = self.parse_price(price_el.get_text(strip=True)) if price_el else None

        # Address
        addr_el = card.select_one('[data-testid="cardmfe-description-box-address"]')
        address = addr_el.get_text(strip=True) if addr_el else self.criteria.get("city", "")

        # Size & rooms from card text "4 Zimmer · 110,4 m² · 1. Geschoss"
        card_text = card.get_text(" ", strip=True)
        size = self.parse_size(card_text)
        rooms = None
        room_match = re.search(r"(\d[,.]?\d*)\s*Zimmer", card_text)
        if room_match:
            rooms = self.parse_rooms(room_match.group(0))

        # Building year from title attr or card text
        year = self.parse_year(title_attr + " " + card_text[:200])

        # Description
        desc_el = card.select_one('[data-testid="cardmfe-description-box-description"]')
        description = desc_el.get_text(strip=True)[:500] if desc_el else ""

        # Image
        images = []
        img_el = (
            card.select_one('[data-testid="cardmfe-image"] img') or
            card.select_one('img[src*="cdn.immowelt"]') or
            card.select_one('img[src*="immowelt"]') or
            card.select_one('img[src^="https"]')
        )
        if img_el:
            src = img_el.get("src") or img_el.get("data-src") or ""
            if src and src.startswith("http") and "logo" not in src.lower():
                images = [src]

        return {
            "source": "Immowelt",
            "external_id": external_id,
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
            "description": description,
            "images": images,
        }
