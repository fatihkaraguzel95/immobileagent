import requests
from bs4 import BeautifulSoup
from typing import Optional
import random
import time


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]


class BaseScraper:
    def __init__(self, criteria: dict):
        self.criteria = criteria
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        })

    def get(self, url: str, **kwargs) -> Optional[BeautifulSoup]:
        try:
            time.sleep(random.uniform(1.0, 2.5))
            resp = self.session.get(url, timeout=15, **kwargs)
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "lxml")
        except requests.RequestException as e:
            print(f"  [HATA] GET {url}: {e}")
            return None

    def scrape(self) -> list:
        raise NotImplementedError

    def parse_price(self, text: str) -> Optional[float]:
        if not text:
            return None
        cleaned = text.replace(".", "").replace(",", ".").replace("€", "").replace("VB", "").strip()
        digits = ""
        for ch in cleaned:
            if ch.isdigit() or ch == ".":
                digits += ch
        try:
            return float(digits) if digits else None
        except ValueError:
            return None

    def parse_size(self, text: str) -> Optional[float]:
        if not text:
            return None
        import re
        match = re.search(r"(\d+[,.]?\d*)\s*m²", text.replace(",", "."))
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return None

    def parse_rooms(self, text: str) -> Optional[float]:
        if not text:
            return None
        import re
        match = re.search(r"(\d+[,.]?\d*)", text.replace(",", "."))
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return None
