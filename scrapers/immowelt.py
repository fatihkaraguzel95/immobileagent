import re
from typing import Optional
from .base import BaseScraper
from models import Listing


class ImmoweltScraper(BaseScraper):
    BASE_URL = "https://www.immowelt.de"

    def build_url(self, page: int = 1) -> str:
        c = self.criteria
        city = c.get("city", "Berlin").lower().replace(" ", "-").replace("ü", "ue").replace("ö", "oe").replace("ä", "ae").replace("ß", "ss")
        listing_type = c.get("type", "rent")
        action = "wohnungen-mieten" if listing_type == "rent" else "wohnungen-kaufen"

        params = []
        if c.get("min_rooms"):
            params.append(f"zi={int(c['min_rooms'])}")
        if c.get("max_rooms"):
            params.append(f"zis={int(c['max_rooms'])}")
        if c.get("min_size"):
            params.append(f"wf={int(c['min_size'])}")
        if c.get("max_size"):
            params.append(f"wfs={int(c['max_size'])}")
        if c.get("min_price"):
            params.append(f"pv={int(c['min_price'])}")
        if c.get("max_price"):
            params.append(f"pvs={int(c['max_price'])}")
        if page > 1:
            params.append(f"cp={page}")

        query = "&".join(params)
        url = f"{self.BASE_URL}/liste/{city}/{action}"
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

            # Immowelt listing cards
            listings = soup.select(".SearchList [data-testid='serp-core-classified-card']")
            if not listings:
                listings = soup.select("[data-testid='serp-core-classified-card']")
            if not listings:
                listings = soup.select(".cardItem, .EstateItem")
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
            title_el = item.select_one("h2, [data-testid='card-mfe-headline'], .cardmfe-headline")
            title = title_el.get_text(strip=True) if title_el else "N/A"

            # Price
            price_el = item.select_one("[data-testid='card-mfe-price'], .cardmfe-price, .price")
            price_text = price_el.get_text(strip=True) if price_el else ""
            price = self.parse_price(price_text)

            # Size
            size_el = item.select_one("[data-testid='card-mfe-livingspace'], .cardmfe-livingspace")
            size_text = size_el.get_text(strip=True) if size_el else ""
            # Also try to find m² in generic fact elements
            if not size_text:
                for el in item.select(".cardmfe-keyFact, .fact"):
                    t = el.get_text(strip=True)
                    if "m²" in t:
                        size_text = t
                        break
            size = self.parse_size(size_text)

            # Rooms
            rooms_el = item.select_one("[data-testid='card-mfe-rooms'], .cardmfe-rooms")
            rooms_text = rooms_el.get_text(strip=True) if rooms_el else ""
            if not rooms_text:
                for el in item.select(".cardmfe-keyFact, .fact"):
                    t = el.get_text(strip=True)
                    if "Zi" in t or "Zimmer" in t:
                        rooms_text = t
                        break
            rooms = self.parse_rooms(rooms_text)

            # Address
            addr_el = item.select_one("[data-testid='card-mfe-address'], .cardmfe-address, .location")
            address = addr_el.get_text(strip=True) if addr_el else self.criteria.get("city", "")

            # URL
            link_el = item.select_one("a[href]")
            href = link_el.get("href", "") if link_el else ""
            if href and not href.startswith("http"):
                href = self.BASE_URL + href
            if not href:
                return None

            # Description
            desc_el = item.select_one("[data-testid='card-mfe-description'], .description, .cardmfe-description")
            description = desc_el.get_text(strip=True) if desc_el else ""

            return Listing(
                source="Immowelt",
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
