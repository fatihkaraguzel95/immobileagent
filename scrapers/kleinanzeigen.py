import re
from typing import Optional
from .base import BaseScraper
from models import Listing


class KleinanzeigenScraper(BaseScraper):
    BASE_URL = "https://www.kleinanzeigen.de"

    def build_url(self, page: int = 1) -> str:
        c = self.criteria
        city = c.get("city", "Berlin")
        listing_type = c.get("type", "rent")

        # Kleinanzeigen category: mietwohnungen or eigentumswohnungen
        category = "s-mietwohnungen" if listing_type == "rent" else "s-eigentumswohnungen"

        # Price and size are filter params
        params = []
        if c.get("min_price") or c.get("max_price"):
            min_p = int(c.get("min_price", 0))
            max_p = int(c.get("max_price", 99999))
            params.append(f"preis:{min_p}:{max_p}")
        if c.get("min_size") or c.get("max_size"):
            min_s = int(c.get("min_size", 0))
            max_s = int(c.get("max_size", 9999))
            params.append(f"wohnflaeche:{min_s}:{max_s}")
        if c.get("min_rooms") or c.get("max_rooms"):
            min_r = c.get("min_rooms", 1)
            max_r = c.get("max_rooms", 99)
            params.append(f"zimmer:{min_r}:{max_r}")

        city_slug = city.lower().replace(" ", "-").replace("ü", "ue").replace("ö", "oe").replace("ä", "ae")
        filter_str = "/".join(params)

        if page == 1:
            if filter_str:
                url = f"{self.BASE_URL}/{category}/{city_slug}/{filter_str}/c203"
            else:
                url = f"{self.BASE_URL}/{category}/{city_slug}/c203"
        else:
            if filter_str:
                url = f"{self.BASE_URL}/{category}/{city_slug}/{filter_str}/c203/seite:{page}"
            else:
                url = f"{self.BASE_URL}/{category}/{city_slug}/c203/seite:{page}"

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

            listings = soup.select("#srchrslt-adtable article.aditem")
            if not listings:
                listings = soup.select("article.aditem")
            if not listings:
                listings = soup.select("li.ad-listitem article")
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
            title_el = item.select_one("h2.text-module-begin a, .ellipsis a, h2 a")
            title = title_el.get_text(strip=True) if title_el else "N/A"

            # Price
            price_el = item.select_one(".aditem-main--middle--price-shipping--price")
            price_text = price_el.get_text(strip=True) if price_el else ""
            price = self.parse_price(price_text)

            # Description / details
            desc_el = item.select_one(".aditem-main--middle--description")
            description = desc_el.get_text(strip=True) if desc_el else ""

            # Size and rooms from description or tags
            size = None
            rooms = None
            tags_el = item.select(".simpletag")
            for tag in tags_el:
                t = tag.get_text(strip=True)
                if "m²" in t:
                    size = self.parse_size(t)
                elif "Zimmer" in t or "Zi." in t:
                    rooms = self.parse_rooms(t)

            # Try extracting from description
            if not size:
                size_match = re.search(r"(\d+[,.]?\d*)\s*m²", description)
                if size_match:
                    size = float(size_match.group(1).replace(",", "."))
            if not rooms:
                rooms_match = re.search(r"(\d+[,.]?\d*)\s*[-\s]?[Zz]immer", description)
                if rooms_match:
                    rooms = float(rooms_match.group(1).replace(",", "."))

            # Address
            addr_el = item.select_one(".aditem-main--top--left")
            address = addr_el.get_text(strip=True) if addr_el else self.criteria.get("city", "")

            # URL
            link_el = item.select_one("h2 a, a.ellipsis")
            href = link_el.get("href", "") if link_el else ""
            if href and not href.startswith("http"):
                href = self.BASE_URL + href
            if not href:
                return None

            return Listing(
                source="Kleinanzeigen",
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
