from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class Listing:
    source: str
    title: str
    price: Optional[float]
    price_unit: str  # "€/Monat" or "€"
    size: Optional[float]  # m²
    rooms: Optional[float]
    address: str
    url: str
    description: str = ""
    images: list = field(default_factory=list)
    scraped_at: datetime = field(default_factory=datetime.now)
    listing_type: str = "rent"  # "rent" or "buy"

    @property
    def price_per_sqm(self) -> Optional[float]:
        if self.price and self.size and self.size > 0:
            return round(self.price / self.size, 2)
        return None

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "title": self.title,
            "price": self.price,
            "price_unit": self.price_unit,
            "size": self.size,
            "rooms": self.rooms,
            "address": self.address,
            "url": self.url,
            "description": self.description[:200] if self.description else "",
            "price_per_sqm": self.price_per_sqm,
            "listing_type": self.listing_type,
            "scraped_at": self.scraped_at.isoformat(),
        }
