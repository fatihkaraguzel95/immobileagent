import time
import random
import re
import logging
from typing import Optional
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
]


class BaseScraper:
    def __init__(self, criteria: dict = None):
        self.criteria = criteria or {}
        self.session = requests.Session()
        self._rotate_user_agent()

    def _rotate_user_agent(self):
        ua = random.choice(USER_AGENTS)
        self.session.headers.update({
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Cache-Control": "max-age=0",
        })

    def get(self, url: str) -> Optional[BeautifulSoup]:
        delay = random.uniform(1.0, 2.5)
        time.sleep(delay)
        self._rotate_user_agent()
        try:
            resp = self.session.get(url, timeout=20, allow_redirects=True)
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "lxml")
        except requests.exceptions.HTTPError as e:
            logger.warning(f"HTTP error fetching {url}: {e}")
            return None
        except requests.exceptions.RequestException as e:
            logger.warning(f"Request error fetching {url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error fetching {url}: {e}")
            return None

    def parse_price(self, text: str) -> Optional[float]:
        if not text:
            return None
        text = text.strip()
        # If multiple prices are concatenated (e.g. "562 €580 €"), take only the first
        m = re.search(r"([\d.,]+)\s*[€$£]", text)
        if m:
            text = m.group(0)
        # Remove currency symbols, spaces, "Kaltmiete" etc
        cleaned = re.sub(r"[€$£\s]", "", text)
        cleaned = re.sub(r"/.*$", "", cleaned)   # remove /Monat etc
        cleaned = re.sub(r"[a-zA-Z].*$", "", cleaned)  # remove trailing words
        cleaned = cleaned.strip()
        if not cleaned:
            return None
        # Detect German number format
        if "," in cleaned and "." in cleaned:
            # "1.234,56" → thousands=dot, decimal=comma
            cleaned = cleaned.replace(".", "").replace(",", ".")
        elif "," in cleaned:
            # "1.234,50" or "630,00" → comma is decimal OR thousands
            # If comma has exactly 2 digits after it, treat as decimal
            if re.search(r",\d{2}$", cleaned):
                cleaned = cleaned.replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif "." in cleaned:
            # "1.100" or "1.234.567" → dot is German thousands separator
            # Remove if it's followed by exactly 3 digits (or multiple such groups)
            if re.match(r"^\d{1,3}(\.\d{3})+$", cleaned):
                cleaned = cleaned.replace(".", "")
            # else leave as-is (actual decimal like "562.5")
        cleaned = re.sub(r"[^\d.]", "", cleaned)
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None

    def parse_size(self, text: str) -> Optional[float]:
        if not text:
            return None
        # Match number before m²
        match = re.search(r"([\d.,]+)\s*m[²2]", text, re.IGNORECASE)
        if match:
            raw = match.group(1).replace(".", "").replace(",", ".")
            try:
                return float(raw)
            except ValueError:
                return None
        return None

    def parse_rooms(self, text: str) -> Optional[float]:
        if not text:
            return None
        match = re.search(r"([\d,]+)\s*(?:Zimmer|Zi\.?|rooms?|zim\.?)", text, re.IGNORECASE)
        if match:
            raw = match.group(1).replace(",", ".")
            try:
                return float(raw)
            except ValueError:
                return None
        # Try standalone number
        match = re.search(r"^([\d,]+)$", text.strip())
        if match:
            try:
                return float(match.group(1).replace(",", "."))
            except ValueError:
                return None
        return None

    def parse_year(self, text: str) -> Optional[int]:
        if not text:
            return None
        match = re.search(r"\b(19[0-9]{2}|20[0-2][0-9])\b", text)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                return None
        return None
