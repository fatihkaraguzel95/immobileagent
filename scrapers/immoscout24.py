import re
from typing import Optional
from .base import BaseScraper
from models import Listing

# ImmobilienScout24 city slug mapping (common cities)
CITY_SLUGS = {
    "Berlin": "berlin",
    "Hamburg": "hamburg",
    "München": "muenchen",
    "Munich": "muenchen",
    "Frankfurt": "frankfurt-am-main",
    "Köln": "koeln",
    "Cologne": "koeln",
    "Stuttgart": "stuttgart",
    "Düsseldorf": "duesseldorf",
    "Dortmund": "dortmund",
    "Essen": "essen",
    "Leipzig": "leipzig",
    "Bremen": "bremen",
    "Dresden": "dresden",
    "Hannover": "hannover",
    "Nürnberg": "nuernberg",
    "Nuremberg": "nuernberg",
    "Duisburg": "duisburg",
    "Bochum": "bochum",
    "Wuppertal": "wuppertal",
    "Bonn": "bonn",
    "Münster": "muenster",
    "Mannheim": "mannheim",
    "Karlsruhe": "karlsruhe",
    "Augsburg": "augsburg",
    "Wiesbaden": "wiesbaden",
    "Mönchengladbach": "moenchengladbach",
    "Gelsenkirchen": "gelsenkirchen",
    "Aachen": "aachen",
    "Braunschweig": "braunschweig",
    "Kiel": "kiel",
    "Chemnitz": "chemnitz",
    "Halle": "halle-saale",
    "Magdeburg": "magdeburg",
    "Freiburg": "freiburg-im-breisgau",
    "Krefeld": "krefeld",
    "Mainz": "mainz",
    "Lübeck": "luebeck",
    "Erfurt": "erfurt",
    "Oberhausen": "oberhausen",
    "Rostock": "rostock",
    "Kassel": "kassel",
    "Hagen": "hagen",
    "Potsdam": "potsdam",
    "Saarbrücken": "saarbruecken",
    "Hamm": "hamm",
    "Mülheim": "muelheim-an-der-ruhr",
    "Osnabrück": "osnabrueck",
    "Ludwigshafen": "ludwigshafen-am-rhein",
    "Leverkusen": "leverkusen",
    "Oldenburg": "oldenburg",
    "Neuss": "neuss",
    "Heidelberg": "heidelberg",
    "Paderborn": "paderborn",
    "Darmstadt": "darmstadt",
    "Regensburg": "regensburg",
}


class ImmoScout24Scraper(BaseScraper):
    BASE_URL = "https://www.immobilienscout24.de"

    def build_url(self, page: int = 1) -> str:
        c = self.criteria
        city = c.get("city", "Berlin")
        city_slug = CITY_SLUGS.get(city, city.lower().replace(" ", "-"))
        listing_type = c.get("type", "rent")
        action = "mieten" if listing_type == "rent" else "kaufen"

        params = []
        if c.get("min_price"):
            params.append(f"preisVonWert={int(c['min_price'])}")
        if c.get("max_price"):
            params.append(f"preisBisWert={int(c['max_price'])}")
        if c.get("min_size"):
            params.append(f"wohnflaecheVon={int(c['min_size'])}")
        if c.get("max_size"):
            params.append(f"wohnflaecheBis={int(c['max_size'])}")
        if c.get("min_rooms"):
            params.append(f"zimmerVonWert={c['min_rooms']}")
        if c.get("max_rooms"):
            params.append(f"zimmerBisWert={c['max_rooms']}")
        if page > 1:
            params.append(f"pagenumber={page}")

        query = "&".join(params)
        url = f"{self.BASE_URL}/Suche/{action}/{city_slug}/wohnung"
        if query:
            url += f"?{query}"
        return url

    def scrape(self) -> list[Listing]:
        results = []
        max_results = self.criteria.get("max_results", 20)

        for page in range(1, 4):
            if len(results) >= max_results:
                break

            url = self.build_url(page)
            soup = self.get(url)
            if not soup:
                break

            # ImmoScout24 listings are in article tags with specific attributes
            listings = soup.find_all("article", attrs={"data-id": True})

            # Fallback: try other selectors
            if not listings:
                listings = soup.select("li[data-id]")
            if not listings:
                listings = soup.select(".result-list__listing")

            if not listings:
                break

            for item in listings:
                if len(results) >= max_results:
                    break
                listing = self._parse_listing(item)
                if listing:
                    results.append(listing)

        return results

    def _parse_listing(self, item) -> Optional[Listing]:
        try:
            # Title
            title_el = item.select_one("h2, .result-list-entry__brand-title, [data-testid='result-list-entry-title']")
            title = title_el.get_text(strip=True) if title_el else "N/A"

            # Price
            price_el = item.select_one(".result-list-entry__primary-criterion, [data-testid='result-list-entry-price']")
            price_text = price_el.get_text(strip=True) if price_el else ""
            price = self.parse_price(price_text)

            # Size and rooms from criteria items
            criteria_items = item.select(".result-list-entry__criteria li, .critera-item")
            size_text = ""
            rooms_text = ""

            for ci in criteria_items:
                text = ci.get_text(strip=True)
                if "m²" in text:
                    size_text = text
                elif "Zi" in text or "Zimmer" in text:
                    rooms_text = text

            # Fallback: look for data attributes
            if not size_text:
                size_el = item.select_one("[data-testid='result-list-entry-area']")
                if size_el:
                    size_text = size_el.get_text(strip=True)

            if not rooms_text:
                rooms_el = item.select_one("[data-testid='result-list-entry-rooms']")
                if rooms_el:
                    rooms_text = rooms_el.get_text(strip=True)

            size = self.parse_size(size_text)
            rooms = self.parse_rooms(rooms_text)

            # Address
            addr_el = item.select_one(".result-list-entry__address, [data-testid='result-list-entry-address']")
            address = addr_el.get_text(strip=True) if addr_el else self.criteria.get("city", "")

            # URL
            link_el = item.select_one("a[href*='/expose/']")
            if not link_el:
                link_el = item.select_one("a")
            href = link_el.get("href", "") if link_el else ""
            if href and not href.startswith("http"):
                href = self.BASE_URL + href
            if not href:
                return None

            # Description
            desc_el = item.select_one(".result-list-entry__description")
            description = desc_el.get_text(strip=True) if desc_el else ""

            return Listing(
                source="ImmobilienScout24",
                title=title,
                price=price,
                price_unit="€/Monat" if self.criteria.get("type") == "rent" else "€",
                size=size,
                rooms=rooms,
                address=address,
                url=href,
                description=description,
                listing_type=self.criteria.get("type", "rent"),
            )
        except Exception:
            return None
