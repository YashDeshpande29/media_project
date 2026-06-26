import csv
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import func
from models import SessionLocal
from models.review import Review
from models.media import Media
from models.favorite import Favorite
from patterns.observer import ReviewSubject, RedisNotificationObserver
from services.auth_service import AuthService
from services.cache_service import CacheService

logger = logging.getLogger(__name__)


class ReviewService:

    @staticmethod
    def add_review(media_id, rating, comment):
        user = AuthService.get_current_user()
        if not user:
            print("Please login first")
            return

        db = SessionLocal()
        try:
            media = db.query(Media).filter_by(id=media_id).first()
            if not media:
                print("Media not found")
                return

            # Check if review by this user for this media already exists
            existing_review = db.query(Review).filter_by(user_id=user.id, media_id=media_id).first()
            if existing_review:
                existing_review.rating = rating
                existing_review.comment = comment
                db.commit()
                action = "updated"
            else:
                review = Review(
                    user_id=user.id,
                    media_id=media_id,
                    rating=rating,
                    comment=comment
                )
                db.add(review)
                db.commit()
                action = "added"

            avg = db.query(func.avg(Review.rating)) \
                    .filter(Review.media_id == media_id) \
                    .scalar()
            media.average_rating = round(avg, 2)
            db.commit()

            cache = CacheService()
            cache.delete_pattern("recommend:*")
            cache.delete_pattern("media:list:*")

            logger.info(f"Review {action}: user=%s media_id=%s rating=%s", user.username, media_id, rating)
            print(f"✅ Review {action} successfully")

        finally:
            db.close()

        # Observer pattern: create subject and attach observer
        subject = ReviewSubject()
        subject.attach(RedisNotificationObserver())
        subject.notify(media_id, user.id, user.username, rating, comment)

    @staticmethod
    def add_favorite(media_id):

        user = AuthService.get_current_user()
        if not user:
            print("Please login first")
            return

        db = SessionLocal()
        try:
            media = db.query(Media).filter_by(id=media_id).first()
            if not media:
                print("Media not found")
                return

            existing = db.query(Favorite).filter_by(
                user_id=user.id, media_id=media_id
            ).first()
            if existing:
                print(f"Already in favorites: \"{media.title}\"")
                return

            db.add(Favorite(user_id=user.id, media_id=media_id))
            db.commit()

            cache = CacheService()
            cache.delete_pattern("recommend:*")

            print(f"❤️ Added \"{media.title}\" to favorites")
        finally:
            db.close()

    @staticmethod
    def view_notifications():
        """Long-running notification listener using BLPOP.
        Blocks until a notification arrives — truly real-time, no polling."""

        user = AuthService.get_current_user()
        if not user:
            print("Please login first")
            return

        cache = CacheService()
        if not cache.enabled:
            print("Notifications require Redis")
            return

        key = f"notifications:{user.id}"

        existing = cache.client.lrange(key, 0, -1)
        if existing:
            cache.client.delete(key)
            print(f"\n{len(existing)} unread notification(s):\n")
            for item in existing:
                print(f"  - {ReviewService._format_notification(item)}")
            print()

        print("Listening for notifications in real-time (Ctrl+C to stop)...\n")

        try:
            while True:
                result = cache.client.blpop(key, timeout=1)
                if result:
                    _, raw = result
                    print(f"  [NEW] {ReviewService._format_notification(raw)}")
        except KeyboardInterrupt:
            print("\n\nStopped listening.")


    @staticmethod
    def _format_notification(raw):
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return str(raw)

        reviewer = data.get("reviewer")
        title = data.get("media_title")

        if reviewer and title:
            msg = f'{reviewer} reviewed "{title}"'
            rating = data.get("rating")
            comment = data.get("comment")
            if rating is not None:
                msg += f" - {rating}/5"
            if comment:
                msg += f' - "{comment}"'
            return msg

        if "message" in data:
            return data["message"].replace("\u2014", "-").replace("\u2192", "->")

        return f"New activity on Media #{data.get('media_id', '?')}"

    @staticmethod
    def _process_chunk(chunk, user_id, thread_num):
        """Batch-insert a chunk of reviews in a single transaction."""
        db = SessionLocal()
        try:
            review_objects = []
            for media_id, rating, comment in chunk:
                review_objects.append(Review(
                    user_id=user_id,
                    media_id=media_id,
                    rating=rating,
                    comment=comment,
                ))
            db.add_all(review_objects)
            print(f"Thread {thread_num}: Inserted {len(review_objects)} reviews")
            db.commit()

            affected_ids = set(mid for mid, _, _ in chunk)
            avg_rows = (
                db.query(Review.media_id, func.avg(Review.rating))
                .filter(Review.media_id.in_(affected_ids))
                .group_by(Review.media_id)
                .all()
            )
            avg_map = {mid: round(avg, 2) for mid, avg in avg_rows}

            media_items = db.query(Media).filter(Media.id.in_(affected_ids)).all()
            for m in media_items:
                if m.id in avg_map:
                    m.average_rating = avg_map[m.id]
            db.commit()

        except Exception as e:
            logger.error("Bulk chunk failed (thread %s): %s", thread_num, e)
            db.rollback()
        finally:
            db.close()

    @staticmethod
    def bulk_review(csv_file_path, num_threads=5):

        user = AuthService.get_current_user()
        if not user:
            print("❌ Please login first")
            return

        try:
            with open(csv_file_path, newline='', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                rows = []
                for row in reader:
                    try:
                        media_id = int(row["media_id"])
                        rating = int(row["rating"])
                        comment = row["comment"]
                        if rating < 1 or rating > 5:
                            continue
                        rows.append((media_id, rating, comment))
                    except Exception:
                        continue

        except FileNotFoundError:
            print("❌ CSV file not found")
            return

        if not rows:
            print("No valid reviews found in file.")
            return

        chunk_size = len(rows) // num_threads
        remainder = len(rows) % num_threads
        chunks = []
        start = 0
        for i in range(num_threads):
            end = start + chunk_size + (1 if i < remainder else 0)
            if start < end:
                chunks.append(rows[start:end])
            start = end

        with ThreadPoolExecutor(max_workers=num_threads) as executor:
            futures = []
            for i, chunk in enumerate(chunks, 1):
                futures.append(
                    executor.submit(
                        ReviewService._process_chunk,
                        chunk, user.id, i
                    )
                )
            for f in futures:
                f.result()

        cache_svc = CacheService()
        cache_svc.delete_pattern("recommend:*")
        cache_svc.delete_pattern("media:list:*")

        
        subject = ReviewSubject()
        subject.attach(RedisNotificationObserver())
        subject.bulk_notify(rows, user.id, user.username)

        logger.info("Bulk review complete: %d reviews processed", len(rows))
        print(f"Bulk review done - {len(rows)} reviews processed")