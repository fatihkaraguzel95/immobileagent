import re
import logging
from typing import Optional
from .base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.immobilienscout24.de"

CITY_SLUGS = {
    "berlin": "berlin", "hamburg": "hamburg", "münchen": "muenchen", "munich": "muenchen",
    "frankfurt": "frankfurt-am-main", "köln": "koeln", "cologne": "koeln",
    "stuttgart": "stuttgart", "düsseldorf": "duesseldorf", "dortmund": "dortmund",
    "essen": "essen", "leipzig": "leipzig", "bremen": "bremen", "dresden": "dresden",
    "hannover": "hannover", "nürnberg": "nuernberg", "nuremberg": "nuernberg",
    "duisburg": "duisburg", "bochum": "bochum", "wuppertal": "wuppertal",
    "bonn": "bonn", "münster": "muenster", "mannheim": "mannheim",
    "karlsruhe": "karlsruhe", "augsburg": "augsburg", "wiesbaden": "wiesbaden",
    "gelsenkirchen": "gelsenkirchen", "aachen": "aachen", "braunschweig": "braunschweig",
    "kiel": "kiel", "chemnitz": "chemnitz", "halle": "halle-saale",
    "magdeburg": "magdeburg", "freiburg": "freiburg-im-breisgau", "mainz": "mainz",
    "lübeck": "luebeck", "erfurt": "erfurt", "rostock": "rostock",
    "kassel": "kassel", "saarbrücken": "saarbruecken", "potsdam": "potsdam",
    "heidelberg": "heidelberg", "regensburg": "regensburg", "oldenburg": "oldenburg",
}


class ImmoScout24Scraper(BaseScraper):

    def build_url(self, page: int = 1) -> str:
        c = self.criteria
        city = c.get("city", "Berlin")
        city_slug = CITY_SLUGS.get(city.lower(), city.lower().replace(" ", "-"))
        action = "wohnung-mieten" if c.get("type", "rent") == "rent" else "wohnung-kaufen"

        params = []
        if c.get("min_price"):
            params.append(f"pricefrom={int(c['min_price'])}")
        if c.get("max_price"):
            params.append(f"priceto={int(c['max_price'])}")
        if c.get("min_size"):
            params.append(f"livingspacefrom={int(c['min_size'])}")
        if c.get("max_size"):
            params.append(f"livingspaceto={int(c['max_size'])}")
        if c.get("min_rooms"):
            params.append(f"numberofrooms={c['min_rooms']}")
        if page > 1:
            params.append(f"pagenumber={page}")

        query = "&".join(params)
        url = f"{BASE_URL}/Suche/de/{city_slug}/{action}"
        if query:
            url += f"?{query}"
        return url

    def scrape(self) -> list:
        """Try curl_cffi (Chrome TLS fingerprint), then Playwright, then plain requests."""
        results = self._scrape_curl_cffi()
        if results:
            return results
        logger.info("ImmoScout24: curl_cffi başarısız, Playwright deneniyor...")
        results = self._scrape_playwright()
        if results:
            return results
        logger.info("ImmoScout24: Playwright başarısız, requests ile deneniyor...")
        return self._scrape_requests()

    def _scrape_curl_cffi(self) -> list:
        try:
            from curl_cffi import requests as curl_requests
        except ImportError:
            logger.info("ImmoScout24: curl_cffi yüklü değil")
            return []

        results = []
        seen_urls = set()
        max_results = self.criteria.get("max_results", 30)

        try:
            session = curl_requests.Session(impersonate="chrome124")
            session.headers.update({
                "Accept-Language": "de-DE,de;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            })

            for pg_num in range(1, 3):
                if len(results) >= max_results:
                    break
                url = self.build_url(pg_num)
                logger.info(f"ImmoScout24 curl_cffi: sayfa {pg_num}: {url}")

                import time, random
                time.sleep(random.uniform(2, 4))

                resp = session.get(url, timeout=20, allow_redirects=True)
                if resp.status_code != 200:
                    logger.info(f"ImmoScout24 curl_cffi: HTTP {resp.status_code}")
                    break

                from bs4 import BeautifulSoup
                soup = BeautifulSoup(resp.text, "lxml")

                cards = (
                    soup.select("[data-testid='result-list-entry']") or
                    soup.select("li[data-obid]") or
                    soup.select(".result-list__listing") or
                    soup.select("article.result-list-entry")
                )
                logger.info(f"ImmoScout24 curl_cffi: sayfa {pg_num}'de {len(cards)} kart")

                for card in cards:
                    if len(results) >= max_results:
                        break
                    listing = self._parse_card(card)
                    if listing and listing.get("url") and listing["url"] not in seen_urls:
                        seen_urls.add(listing["url"])
                        results.append(listing)

                if not cards:
                    break

        except Exception as e:
            logger.error(f"ImmoScout24 curl_cffi hatası: {e}")

        logger.info(f"ImmoScout24 curl_cffi: toplam {len(results)} ilan")
        return results

    def _scrape_playwright(self) -> list:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.info("ImmoScout24: Playwright yüklü değil")
            return []

        results = []
        seen_urls = set()
        max_results = self.criteria.get("max_results", 30)

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=[
                        "--no-sandbox", "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled",
                        "--disable-extensions", "--no-first-run",
                    ]
                )
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                    viewport={"width": 1280, "height": 800},
                    locale="de-DE",
                    timezone_id="Europe/Berlin",
                    extra_http_headers={"Accept-Language": "de-DE,de;q=0.9"},
                )
                context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                page = context.new_page()

                for pg_num in range(1, 3):
                    if len(results) >= max_results:
                        break
                    url = self.build_url(pg_num)
                    logger.info(f"ImmoScout24 Playwright: sayfa {pg_num}: {url}")
                    try:
                        page.goto(url, wait_until="networkidle", timeout=30000)
                        page.wait_for_timeout(2000)
                        try:
                            page.click("#acceptAllButton", timeout=3000)
                            page.wait_for_timeout(1000)
                        except Exception:
                            pass

                        html = page.content()
                        from bs4 import BeautifulSoup
                        soup = BeautifulSoup(html, "lxml")

                        cards = (
                            soup.select("[data-testid='result-list-entry']") or
                            soup.select("li[data-obid]") or
                            soup.select(".result-list__listing") or
                            soup.select("article.result-list-entry")
                        )
                        logger.info(f"ImmoScout24 Playwright: sayfa {pg_num}'de {len(cards)} kart")

                        for card in cards:
                            if len(results) >= max_results:
                                break
                            listing = self._parse_card(card)
                            if listing and listing.get("url") and listing["url"] not in seen_urls:
                                seen_urls.add(listing["url"])
                                results.append(listing)

                        if not cards:
                            break

                    except Exception as e:
                        logger.warning(f"ImmoScout24 Playwright sayfa hatası: {e}")
                        break

                browser.close()

        except Exception as e:
            logger.error(f"ImmoScout24 Playwright hatası: {e}")

        logger.info(f"ImmoScout24 Playwright: toplam {len(results)} ilan")
        return results

    def _scrape_requests(self) -> list:
        results = []
        seen_urls = set()
        max_results = self.criteria.get("max_results", 30)

        for page in range(1, 4):
            if len(results) >= max_results:
                break
            url = self.build_url(page)
            logger.info(f"ImmoScout24 requests: sayfa {page}: {url}")
            soup = self.get(url)
            if not soup:
                break

            cards = (
                soup.select("[data-testid='result-list-entry']") or
                soup.select("li[data-obid]") or
                soup.select(".result-list__listing") or
                soup.select("article.result-list-entry")
            )
            if not cards:
                break

            for card in cards:
                if len(results) >= max_results:
                    break
                listing = self._parse_card(card)
                if listing and listing.get("url") and listing["url"] not in seen_urls:
                    seen_urls.add(listing["url"])
                    results.append(listing)

        logger.info(f"ImmoScout24 requests: toplam {len(results)} ilan")
        return results

    def _parse_card(self, card) -> Optional[dict]:
        title_el = (
            card.select_one("[data-testid='result-list-entry-title']") or
            card.select_one("h2.result-list-entry__brand-title") or
            card.select_one("h2")
        )
        title = title_el.get_text(strip=True) if title_el else None

        link_el = card.select_one("a[href*='/expose/']") or card.select_one("a[href]")
        if not link_el:
            return None
        href = link_el.get("href", "")
        url = href if href.startswith("http") else BASE_URL + href
        if not url or "/expose/" not in url:
            return None

        id_match = re.search(r"/expose/(\d+)", url)
        external_id = id_match.group(1) if id_match else None

        price_el = (
            card.select_one(".result-list-entry__primary-criterion") or
            card.select_one("[data-testid='price']")
        )
        price = self.parse_price(price_el.get_text(strip=True)) if price_el else None

        size = rooms = year = None
        for crit in card.select(".result-list-entry__criteria li"):
            text = crit.get_text(strip=True)
            if ("m²" in text or "m2" in text) and size is None:
                size = self.parse_size(text)
            elif ("Zimmer" in text or "Zi." in text) and rooms is None:
                rooms = self.parse_rooms(text)
            elif "Baujahr" in text and year is None:
                year = self.parse_year(text)

        addr_el = (
            card.select_one(".result-list-entry__address") or
            card.select_one("[data-testid='result-list-entry-address']")
        )
        address = addr_el.get_text(strip=True) if addr_el else self.criteria.get("city", "")

        desc_el = card.select_one(".result-list-entry__description")
        description = desc_el.get_text(strip=True)[:500] if desc_el else ""

        listing_type = self.criteria.get("type", "rent")
        return {
            "source": "ImmobilienScout24",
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
        }
