from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime
import uuid


class SearchProfile(BaseModel):
    id: Optional[str] = None
    name: str
    listing_type: str = "rent"  # rent or buy
    city: str = "Berlin"
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    min_size: Optional[float] = None
    max_size: Optional[float] = None
    min_rooms: Optional[float] = None
    max_rooms: Optional[float] = None
    min_building_year: Optional[int] = None
    max_building_year: Optional[int] = None
    sites: Dict[str, bool] = Field(
        default_factory=lambda: {
            "immoscout24": True,
            "immowelt": True,
            "kleinanzeigen": True,
        }
    )
    is_active: bool = True
    created_at: Optional[datetime] = None


class SearchProfileCreate(BaseModel):
    name: str
    listing_type: str = "rent"
    city: str = "Berlin"
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    min_size: Optional[float] = None
    max_size: Optional[float] = None
    min_rooms: Optional[float] = None
    max_rooms: Optional[float] = None
    min_building_year: Optional[int] = None
    max_building_year: Optional[int] = None
    sites: Dict[str, bool] = Field(
        default_factory=lambda: {
            "immoscout24": True,
            "immowelt": True,
            "kleinanzeigen": True,
        }
    )
    is_active: bool = True


class SearchProfileUpdate(BaseModel):
    name: Optional[str] = None
    listing_type: Optional[str] = None
    city: Optional[str] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    min_size: Optional[float] = None
    max_size: Optional[float] = None
    min_rooms: Optional[float] = None
    max_rooms: Optional[float] = None
    min_building_year: Optional[int] = None
    max_building_year: Optional[int] = None
    sites: Optional[Dict[str, bool]] = None
    is_active: Optional[bool] = None


class Listing(BaseModel):
    id: Optional[str] = None
    source: str
    external_id: Optional[str] = None
    title: Optional[str] = None
    listing_type: str = "rent"
    price: Optional[float] = None
    price_unit: str = "€/Monat"
    size: Optional[float] = None
    rooms: Optional[float] = None
    building_year: Optional[int] = None
    address: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    url: str
    description: Optional[str] = None
    images: List[str] = Field(default_factory=list)
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    is_active: bool = True
    profile_id: Optional[str] = None


class ScrapeLog(BaseModel):
    id: Optional[str] = None
    profile_id: Optional[str] = None
    source: str
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    listings_found: int = 0
    listings_new: int = 0
    status: str = "running"
    error: Optional[str] = None


class ListingFilter(BaseModel):
    city: Optional[str] = None
    listing_type: Optional[str] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    min_size: Optional[float] = None
    max_size: Optional[float] = None
    min_rooms: Optional[float] = None
    max_rooms: Optional[float] = None
    source: Optional[str] = None
    sort_by: Optional[str] = "newest"  # price_asc, price_desc, size_asc, size_desc, newest
    limit: int = 20
    offset: int = 0
