import json
import logging
from models import SessionLocal
from models.media import Media
from patterns.factory import MediaFactory
from tabulate import tabulate
from services.auth_service import AuthService
from services.cache_service import CacheService
from argparse import Namespace

logger = logging.getLogger(__name__)


def _type_details(m):
    parts = []
    if m.type == "movie":
        if m.duration_minutes:
            parts.append(f"{m.duration_minutes}min")
        if m.language:
            parts.append(m.language)
    elif m.type == "song":
        if m.duration_seconds:
            parts.append(f"{m.duration_seconds}s")
        if m.album:
            parts.append(m.album)
    elif m.type == "webshow":
        if m.seasons:
            parts.append(f"{m.seasons}S")
        if m.episodes:
            parts.append(f"{m.episodes}ep")
        if m.platform:
            parts.append(m.platform)
    return ", ".join(parts) if parts else "—"


class MediaService:

    @staticmethod
    def add_media(media_type, **kwargs):
        db = SessionLocal()
        try:
            media = MediaFactory.create_media(media_type, **kwargs)
            db.add(media)
            db.commit()
            logger.info("Media added: %s '%s' (id=%s)", media_type, media.title, media.id)
            print(f"Added {media_type}: \"{media.title}\" (id={media.id})")
        finally:
            db.close()

    @staticmethod
    def list_all(cache=None):
        LIST_HEADERS = ["ID", "Type", "Title", "Genre", "Artist/Director",
                        "Year", "Listens", "Avg Rating", "Details"]

        registered = MediaFactory.registered_types()
        print("\nWhat would you like to browse?")
        for i, mtype in enumerate(registered, 1):
            print(f"  {i}. {MediaFactory.get_label(mtype)}")

        choice = input(f"\nEnter choice (1-{len(registered)}): ").strip()
        try:
            media_type = registered[int(choice) - 1]
        except (ValueError, IndexError):
            print("Invalid choice.")
            return

        label = MediaFactory.get_label(media_type)
        cache_key = f"media:list:{media_type}"
        cached = cache.get(cache_key) if cache else None
        if cached:
            print(f"\n⚡ Top 10 {label} (from cache)")
            print(tabulate(cached, headers=LIST_HEADERS, tablefmt="grid"))
            return

        db = SessionLocal()
        try:
            media_list = MediaFactory.get_top_rated(media_type, db, limit=10)

            if not media_list:
                print(f"No {label.lower()} found.")
                return

            table = []
            for m in media_list:
                table.append([
                    m.id,
                    m.type,
                    m.title,
                    m.genre,
                    m.artist_or_director,
                    m.release_year,
                    m.listen_count,
                    round(m.average_rating, 2),
                    _type_details(m),
                ])

            if cache:
                cache.set(cache_key, table)

            print(f"\n🏆 Top 10 {label} (by rating)")
            print(tabulate(table, headers=LIST_HEADERS, tablefmt="grid"))

        finally:
            db.close()


    @staticmethod
    def search(title):
        SEARCH_HEADERS = ["ID", "Type", "Title", "Genre",
                          "Artist/Director", "Year", "Avg Rating", "Details"]

        db = SessionLocal()
        cache = CacheService()
        try:
            cache_key = f"media:search:{title}"
            cached = cache.get(cache_key)
            if cached:
                print("⚡ From Cache")
                print(tabulate(cached, headers=SEARCH_HEADERS, tablefmt="grid"))
                return

            results = db.query(Media).filter(
                Media.title.ilike(f"%{title}%")
            ).all()

            if not results:
                logger.info("Search for '%s' returned no results", title)
                print("No matching media found")
                return

            table = []
            for m in results:
                table.append([
                    m.id,
                    m.type,
                    m.title,
                    m.genre,
                    m.artist_or_director,
                    m.release_year,
                    round(m.average_rating, 2),
                    _type_details(m),
                ])

            cache.set(cache_key, table)
            print(tabulate(table, headers=SEARCH_HEADERS, tablefmt="grid"))

        finally:
            db.close()

    @staticmethod
    def get_top_rated(media_type, db, limit=5):
        return MediaFactory.get_top_rated(media_type, db, limit=limit)

  

    @staticmethod
    def show_top_rated(cache=None):
        registered = ["movie", "song", "webshow"]
        print("\nWhich top-rated media would you like to see?")
        for idx, label in enumerate(registered, 1):
            print(f"  {idx}. {label.capitalize()}s")
        choice = input("\nEnter choice (1-3): ").strip()
        if choice not in {"1", "2", "3"}:
            print("Invalid choice.")
            return
        media_type = registered[int(choice) - 1]
        cache_key = f"media:top_rated:{media_type}"

        # Try to fetch from cache
        if cache:
            cached = cache.get(cache_key)
            if cached:
                try:
                    table = json.loads(cached)
                    print(f"\n⚡ Top Rated {media_type.capitalize()}s (from cache):")
                    for row in table:
                        print(f"{row[0]}: {row[1]} (Rating: {row[2]})")
                    return
                except Exception:
                    pass  # If cache is corrupted, fall back to DB

        db = SessionLocal()
        try:
            top_media = MediaService.get_top_rated(media_type, db)
            if not top_media:
                print(f"No top-rated {media_type}s found.")
                return
            table = []
            for m in top_media:
                table.append([m.id, m.title, round(m.average_rating, 2)])
            if cache:
                cache.set(cache_key, json.dumps(table))
            print(f"\n🏆 Top Rated {media_type.capitalize()}s:")
            for row in table:
                print(f"{row[0]}: {row[1]} (Rating: {row[2]})")
        finally:
            db.close()
