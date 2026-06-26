import random
import hashlib
from faker import Faker
from sqlalchemy import func, text
from models import Base, engine, SessionLocal
from models.user import User
from models.review import Review
from models.favorite import Favorite
from models.media import Media
from patterns.factory import MediaFactory
from services.auth_service import AuthService

fake = Faker()

GENRES = ["Pop", "Rock", "Sci-Fi", "Thriller", "Drama", "Action", "Comedy", "Horror"]
LANGUAGES = ["English", "Hindi", "Spanish", "Korean", "Japanese", "French"]
PLATFORMS = ["netflix", "prime", "hotstar", "youtube", "hulu", "disney+"]


def _fast_hash(password):
    return AuthService.hash_password(password)


def seed_large_data():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        existing_media = db.query(Media).count()
        if existing_media > 100:
            print(f"Database already has {existing_media} media items. Skipping seed.")
            print("To re-seed, delete media_review.db first and run --seed again.")
            return

        print("Seeding large dataset...")

        # --- Users (1000) ---
        common_hash = AuthService.hash_password("1234")
        users = []
        for _ in range(1000):
            users.append(User(
                username=fake.unique.user_name(),
                password_hash=common_hash,
            ))
        db.bulk_save_objects(users)
        db.commit()
        print("1000 users created")
        users = db.query(User).all()

        # --- Media via Factory (1000) ---
        media_objects = []

        for _ in range(400):
            media_objects.append(MediaFactory.create_media(
                "movie",
                title=fake.unique.sentence(nb_words=3),
                genre=random.choice(GENRES),
                artist_or_director=fake.name(),
                release_year=random.randint(1990, 2025),
                listen_count=random.randint(100, 10000),
                duration_minutes=random.randint(80, 210),
                language=random.choice(LANGUAGES),
            ))

        for _ in range(300):
            media_objects.append(MediaFactory.create_media(
                "song",
                title=fake.unique.word(),
                genre=random.choice(GENRES),
                artist_or_director=fake.name(),
                release_year=random.randint(1990, 2025),
                listen_count=random.randint(100, 10000),
                duration_seconds=random.randint(120, 420),
                album=fake.sentence(nb_words=2).rstrip("."),
            ))

        for _ in range(300):
            media_objects.append(MediaFactory.create_media(
                "webshow",
                title=fake.unique.sentence(nb_words=2),
                genre=random.choice(GENRES),
                artist_or_director=fake.name(),
                release_year=random.randint(2005, 2025),
                listen_count=random.randint(100, 10000),
                seasons=random.randint(1, 10),
                platform=random.choice(PLATFORMS),
            ))

        db.bulk_save_objects(media_objects)
        db.commit()
        print("1000 media created via Factory (400 movies, 300 songs, 300 webshows)")

        media_list = db.query(Media).all()
        media_ids = [m.id for m in media_list]
        user_ids = [u.id for u in users]

        # --- Reviews (10,000) in one bulk insert ---
        review_batch = []
        for _ in range(10000):
            review_batch.append(Review(
                user_id=random.choice(user_ids),
                media_id=random.choice(media_ids),
                rating=random.randint(1, 5),
                comment=fake.sentence(),
            ))
        db.bulk_save_objects(review_batch)
        db.commit()
        print("10,000 reviews created")

        # --- Update average ratings with a single SQL statement ---
        db.execute(text("""
            UPDATE media
            SET average_rating = ROUND((
                SELECT AVG(reviews.rating)
                FROM reviews
                WHERE reviews.media_id = media.id
            ), 2)
            WHERE id IN (SELECT DISTINCT media_id FROM reviews)
        """))
        db.commit()
        print("Average ratings calculated")

        # --- Favorites (3000) ---
        seen = set()
        fav_batch = []
        while len(fav_batch) < 3000:
            uid = random.choice(user_ids)
            mid = random.choice(media_ids)
            if (uid, mid) not in seen:
                seen.add((uid, mid))
                fav_batch.append(Favorite(user_id=uid, media_id=mid))
        db.bulk_save_objects(fav_batch)
        db.commit()
        print("3000 favorites created")

        print("Seeding complete!")

    finally:
        db.close()


if __name__ == "__main__":
    seed_large_data()
