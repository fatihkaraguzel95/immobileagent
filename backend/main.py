import os
import logging
from contextlib import asynccontextmanager
from typing import Optional
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

import database
from models import SearchProfileCreate, SearchProfileUpdate
from scheduler import start_scheduler, stop_scheduler, run_now


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting ImmoBilgi...")
    database.init_pool()
    database.init_tables()
    try:
        start_scheduler()
        logger.info("Scheduler started (daily 08:00 Europe/Berlin)")
    except Exception as e:
        logger.error(f"Scheduler error: {e}")
    yield
    try:
        stop_scheduler()
    except Exception:
        pass
    logger.info("ImmoBilgi stopped")


app = FastAPI(title="ImmoBilgi API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))


@app.get("/api/health")
async def health():
    try:
        result = database.execute("SELECT COUNT(*) as cnt FROM listings", fetch="one")
        return {
            "status": "ok",
            "db": "connected",
            "listings": result["cnt"] if result else 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        return {"status": "ok", "db": "error", "error": str(e), "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/api/listings")
async def get_listings(
    profile_id: Optional[str] = Query(None),
    sort_by: Optional[str] = Query("newest"),
    user_id: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    conditions = ["l.is_active = TRUE"]
    params = []

    if profile_id:
        conditions.append("l.profile_id = %s")
        params.append(profile_id)

    where = " AND ".join(conditions)

    rating_sort = sort_by in ("rating_desc", "rating_asc")
    sort_map = {
        "price_asc":   "l.price ASC NULLS LAST",
        "price_desc":  "l.price DESC NULLS LAST",
        "size_asc":    "l.size ASC NULLS LAST",
        "size_desc":   "l.size DESC NULLS LAST",
        "newest":      "l.first_seen_at DESC",
        "oldest":      "l.first_seen_at ASC",
        "rating_desc": "user_rating DESC NULLS LAST, l.first_seen_at DESC",
        "rating_asc":  "user_rating ASC NULLS LAST, l.first_seen_at DESC",
    }
    order = sort_map.get(sort_by or "newest", "l.first_seen_at DESC")

    # Always LEFT JOIN ratings so we can return user_rating column
    join_clause = ""
    select_extra = ""
    if user_id:
        join_clause = "LEFT JOIN listing_ratings r ON r.listing_id = l.id AND r.user_id = %s"
        select_extra = ", r.rating AS user_rating, COALESCE(l.price_override, l.price) AS display_price"
        # user_id goes first in params for the JOIN, before WHERE conditions
        join_params = [user_id]
    else:
        join_params = []
        select_extra = ", NULL::integer AS user_rating, COALESCE(l.price_override, l.price) AS display_price"

    try:
        count_row = database.execute(
            f"SELECT COUNT(*) as cnt FROM listings l {join_clause} WHERE {where}",
            join_params + params if join_params else params,
            fetch="one"
        )
        total = count_row["cnt"] if count_row else 0

        rows = database.execute(
            f"SELECT l.* {select_extra} FROM listings l {join_clause} WHERE {where} ORDER BY {order} LIMIT %s OFFSET %s",
            join_params + params + [limit, offset],
            fetch="all"
        )

        return {
            "listings": [dict(r) for r in (rows or [])],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    except Exception as e:
        logger.error(f"Error fetching listings: {e}")
        return {"listings": [], "total": 0, "limit": limit, "offset": offset}


@app.patch("/api/listings/{listing_id}")
async def update_listing(listing_id: str, body: dict):
    allowed = {"notes", "price_override", "title"}
    data = {k: v for k, v in body.items() if k in allowed}
    if not data:
        raise HTTPException(status_code=400, detail="No editable fields provided")
    set_clause = ", ".join(f"{k} = %s" for k in data)
    try:
        row = database.execute(
            f"UPDATE listings SET {set_clause} WHERE id = %s RETURNING *",
            list(data.values()) + [listing_id],
            fetch="one"
        )
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found")
        return dict(row)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/api/listings/{listing_id}/hide")
async def hide_listing(listing_id: str):
    try:
        database.execute(
            "UPDATE listings SET is_active = FALSE WHERE id = %s",
            [listing_id]
        )
        return {"status": "hidden", "id": listing_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/listings/{listing_id}/rate")
async def rate_listing(listing_id: str, body: dict):
    user_id = (body.get("user_id") or "").strip()
    rating = body.get("rating")
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id required")
    if rating is None or not (1 <= int(rating) <= 5):
        raise HTTPException(status_code=400, detail="rating must be 1-5")
    try:
        database.execute(
            """
            INSERT INTO listing_ratings (user_id, listing_id, rating)
            VALUES (%s, %s, %s)
            ON CONFLICT (user_id, listing_id) DO UPDATE SET rating = EXCLUDED.rating, rated_at = NOW()
            """,
            [user_id, listing_id, int(rating)]
        )
        return {"status": "ok", "listing_id": listing_id, "rating": int(rating)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/listings/{listing_id}/rate")
async def delete_rating(listing_id: str, user_id: str = Query(...)):
    try:
        database.execute(
            "DELETE FROM listing_ratings WHERE user_id = %s AND listing_id = %s",
            [user_id, listing_id]
        )
        return {"status": "deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/ratings")
async def get_user_ratings(user_id: str = Query(...)):
    try:
        rows = database.execute(
            "SELECT listing_id::text, rating FROM listing_ratings WHERE user_id = %s",
            [user_id], fetch="all"
        )
        return {r["listing_id"]: r["rating"] for r in (rows or [])}
    except Exception as e:
        logger.error(f"Ratings fetch error: {e}")
        return {}


@app.get("/api/listings/stats")
async def get_stats(profile_id: Optional[str] = Query(None)):
    conditions = ["is_active = TRUE"]
    params = []
    if profile_id:
        conditions.append("profile_id = %s")
        params.append(profile_id)
    where = " AND ".join(conditions)
    try:
        row = database.execute(
            f"""
            SELECT
                COUNT(*) as total,
                AVG(COALESCE(price_override, price)) as avg_price,
                MIN(COALESCE(price_override, price)) as min_price,
                MAX(COALESCE(price_override, price)) as max_price,
                COUNT(CASE WHEN source = 'ImmobilienScout24' THEN 1 END) as immoscout24,
                COUNT(CASE WHEN source = 'Immowelt' THEN 1 END) as immowelt,
                COUNT(CASE WHEN source = 'Kleinanzeigen' THEN 1 END) as kleinanzeigen,
                COUNT(CASE WHEN first_seen_at > NOW() - INTERVAL '24 hours' THEN 1 END) as new_today
            FROM listings WHERE {where}
            """,
            params if params else None,
            fetch="one"
        )
        if not row:
            return {"total": 0}
        d = dict(row)
        d["avg_price"] = round(float(d["avg_price"]), 2) if d["avg_price"] else None
        d["min_price"] = float(d["min_price"]) if d["min_price"] else None
        d["max_price"] = float(d["max_price"]) if d["max_price"] else None
        d["by_source"] = {
            "ImmobilienScout24": d.pop("immoscout24", 0),
            "Immowelt": d.pop("immowelt", 0),
            "Kleinanzeigen": d.pop("kleinanzeigen", 0),
        }
        return d
    except Exception as e:
        logger.error(f"Stats error: {e}")
        return {"total": 0, "by_source": {}}


@app.get("/api/search-profiles")
async def get_profiles():
    try:
        rows = database.execute(
            "SELECT * FROM search_profiles ORDER BY created_at DESC",
            fetch="all"
        )
        return [dict(r) for r in (rows or [])]
    except Exception as e:
        logger.error(f"Error fetching profiles: {e}")
        return []


@app.post("/api/search-profiles", status_code=201)
async def create_profile(profile: SearchProfileCreate):
    import json
    try:
        row = database.execute(
            """
            INSERT INTO search_profiles
              (name, listing_type, city, min_price, max_price, min_size, max_size,
               min_rooms, max_rooms, min_building_year, max_building_year, sites, is_active)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            RETURNING *
            """,
            (
                profile.name, profile.listing_type, profile.city,
                profile.min_price, profile.max_price,
                profile.min_size, profile.max_size,
                profile.min_rooms, profile.max_rooms,
                profile.min_building_year, profile.max_building_year,
                json.dumps(profile.sites) if profile.sites else None,
                profile.is_active,
            ),
            fetch="one"
        )
        return dict(row)
    except Exception as e:
        logger.error(f"Create profile error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/search-profiles/{profile_id}")
async def update_profile(profile_id: str, profile: SearchProfileUpdate):
    import json
    data = {k: v for k, v in profile.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="No fields to update")
    if "sites" in data:
        data["sites"] = json.dumps(data["sites"])
    set_clause = ", ".join(f"{k} = %s" for k in data.keys())
    try:
        row = database.execute(
            f"UPDATE search_profiles SET {set_clause} WHERE id = %s RETURNING *",
            list(data.values()) + [profile_id],
            fetch="one"
        )
        if not row:
            raise HTTPException(status_code=404, detail="Profile not found")
        return dict(row)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/search-profiles/{profile_id}")
async def delete_profile(profile_id: str):
    try:
        database.execute("DELETE FROM search_profiles WHERE id = %s", [profile_id])
        return {"status": "deleted", "id": profile_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/search-profiles/{profile_id}/listings")
async def clear_profile_listings(profile_id: str):
    try:
        database.execute("DELETE FROM listings WHERE profile_id = %s", [profile_id])
        return {"status": "cleared", "profile_id": profile_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/search-profiles/{profile_id}/rescrape")
async def rescrape_profile(profile_id: str, background_tasks: BackgroundTasks):
    try:
        database.execute("DELETE FROM listings WHERE profile_id = %s", [profile_id])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    background_tasks.add_task(run_now, profile_id)
    return {
        "status": "started",
        "message": "İlanlar temizlendi, yeniden tarama başlatıldı",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/scrape/run")
async def trigger_scrape(
    background_tasks: BackgroundTasks,
    profile_id: Optional[str] = Query(None),
):
    background_tasks.add_task(run_now, profile_id)
    return {
        "status": "started",
        "message": f"Scrape tetiklendi: {'profil ' + profile_id if profile_id else 'tüm aktif profiller'}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/scrape/logs")
async def get_logs(limit: int = Query(50, ge=1, le=200)):
    try:
        rows = database.execute(
            "SELECT * FROM scrape_logs ORDER BY started_at DESC LIMIT %s",
            [limit], fetch="all"
        )
        return [dict(r) for r in (rows or [])]
    except Exception as e:
        logger.error(f"Logs error: {e}")
        return []


if os.path.isdir(FRONTEND_DIR):
    @app.get("/")
    async def serve_root():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404)
        static_file = os.path.join(FRONTEND_DIR, full_path)
        if os.path.isfile(static_file):
            return FileResponse(static_file)
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
else:
    @app.get("/")
    async def root():
        return {"message": "ImmoBilgi API", "docs": "/docs"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("APP_PORT", "8080"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
