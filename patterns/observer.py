import json
import logging
from collections import defaultdict
from models import SessionLocal
from models.favorite import Favorite
from models.media import Media
from services.cache_service import CacheService

logger = logging.getLogger(__name__)

# Observer base class
class Observer:
    def notify(self, *args, **kwargs):
        pass

# Concrete observer for Redis notifications
class RedisNotificationObserver(Observer):
    def notify(self, media_id, reviewer_user_id, reviewer_username, rating=None, comment=None):
        db = SessionLocal()
        cache = CacheService()
        try:
            favorites = (
                db.query(Favorite)
                .filter_by(media_id=media_id)
                .filter(Favorite.user_id != reviewer_user_id)
                .all()
            )
            if not favorites:
                return
            media = db.query(Media).filter_by(id=media_id).first()
            title = media.title if media else f"Media #{media_id}"
            media_type = media.type if media else "media"
            msg = f'{reviewer_username} reviewed {media_type} "{title}"'
            if rating is not None:
                msg += f" - {rating}/5"
            if comment:
                msg += f' - "{comment}"'
            if cache.enabled:
                for fav in favorites:
                    cache.client.rpush(
                        f"notifications:{fav.user_id}",
                        json.dumps({"media_id": media_id, "message": msg})
                    )
        finally:
            db.close()

    def bulk_notify(self, reviews, reviewer_user_id, reviewer_username):
        db = SessionLocal()
        cache = CacheService()
        try:
            if not cache.enabled:
                return
            unique_ids = list({mid for mid, _, _ in reviews})
            favorites = (
                db.query(Favorite)
                .filter(Favorite.media_id.in_(unique_ids))
                .filter(Favorite.user_id != reviewer_user_id)
                .all()
            )
            if not favorites:
                return
            fav_map = defaultdict(set)
            for fav in favorites:
                fav_map[fav.media_id].add(fav.user_id)
            media_rows = db.query(Media).filter(Media.id.in_(unique_ids)).all()
            media_info = {m.id: (m.title, m.type or "media") for m in media_rows}
            pipe = cache.client.pipeline()
            count = 0
            for media_id, rating, comment in reviews:
                user_ids = fav_map.get(media_id)
                if not user_ids:
                    continue
                title, media_type = media_info.get(media_id, (f"Media #{media_id}", "media"))
                msg = f'{reviewer_username} reviewed {media_type} "{title}" - {rating}/5'
                if comment:
                    msg += f' - "{comment}"'
                payload = json.dumps({"media_id": media_id, "message": msg})
                for uid in user_ids:
                    pipe.rpush(f"notifications:{uid}", payload)
                    count += 1
            if count:
                pipe.execute()
                logger.info("Bulk notifications sent: %d messages", count)
        finally:
            db.close()

# Subject class
class ReviewSubject:
    def __init__(self):
        self._observers = []

    def attach(self, observer: Observer):
        self._observers.append(observer)

    def detach(self, observer: Observer):
        self._observers.remove(observer)

    def notify(self, media_id, reviewer_user_id, reviewer_username, rating=None, comment=None):
        for observer in self._observers:
            observer.notify(media_id, reviewer_user_id, reviewer_username, rating, comment)

    def bulk_notify(self, reviews, reviewer_user_id, reviewer_username):
        for observer in self._observers:
            if hasattr(observer, "bulk_notify"):
                observer.bulk_notify(reviews, reviewer_user_id, reviewer_username)
