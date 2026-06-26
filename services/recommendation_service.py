import logging
from models import SessionLocal
from models.media import Media
from models.review import Review
from models.favorite import Favorite
from collections import Counter
from tabulate import tabulate
from services.auth_service import AuthService
from services.cache_service import CacheService
from patterns.factory import MediaFactory

logger = logging.getLogger(__name__)

HEADERS = ["ID", "Title", "Genre", "Artist/Director", "Avg Rating"]


class RecommendationService:

    @staticmethod
    def _build_profile(db, user_id):
        """Analyze user's reviews AND favorites to build preference profile."""

        reviews = (
            db.query(Review.rating, Media.genre, Media.artist_or_director)
            .join(Media, Review.media_id == Media.id)
            .filter(Review.user_id == user_id)
            .all()
        )

        fav_items = (
            db.query(Media.genre, Media.artist_or_director)
            .join(Favorite, Favorite.media_id == Media.id)
            .filter(Favorite.user_id == user_id)
            .all()
        )

        if not reviews and not fav_items:
            return None

        genre_counter = Counter()
        artist_counter = Counter()
        genre_ratings = {}

        for rating, genre, artist in reviews:
            if genre:
                genre_counter[genre] += 1
                genre_ratings.setdefault(genre, []).append(rating)
            if artist:
                artist_counter[artist] += 1

        fav_genres_from_favorites = set()
        fav_artists_from_favorites = set()
        for genre, artist in fav_items:
            if genre:
                genre_counter[genre] += 2
                fav_genres_from_favorites.add(genre)
            if artist:
                artist_counter[artist] += 2
                fav_artists_from_favorites.add(artist)

        fav_genres = set(g for g, _ in genre_counter.most_common(3))
        fav_artists = set(a for a, _ in artist_counter.most_common(3))

        avg_user_rating = 0.0
        if reviews:
            avg_user_rating = sum(r for r, _, _ in reviews) / len(reviews)

        return {
            "fav_genres": fav_genres,
            "fav_artists": fav_artists,
            "fav_genres_from_favorites": fav_genres_from_favorites,
            "fav_artists_from_favorites": fav_artists_from_favorites,
            "genre_avg": {g: sum(rs) / len(rs) for g, rs in genre_ratings.items()},
            "avg_rating": avg_user_rating,
            "review_count": len(reviews),
            "favorite_count": len(fav_items),
        }

    @staticmethod
    def recommend(top_n=5, cache=None):

        user = AuthService.get_current_user()
        if not user:
            print("Please login first")
            return

        registered = MediaFactory.registered_types()
        print("\nWhat type of media do you want recommendations for?")
        for i, mtype in enumerate(registered, 1):
            print(f"  {i}. {MediaFactory.get_label(mtype)}")

        type_choice = input(f"\nEnter choice (1-{len(registered)}): ").strip()
        try:
            media_type = registered[int(type_choice) - 1]
        except (ValueError, IndexError):
            print("Invalid choice.")
            return

        label = MediaFactory.get_label(media_type)
        db = SessionLocal()
        cache = cache or CacheService()

        try:
            profile = RecommendationService._build_profile(db, user.id)

            if not profile:
                logger.info("No profile for user=%s, falling back to top-rated %s", user.username, label)
                print(f"\nNo reviews or favorites yet. Showing top-rated {label} instead.\n")
                top_items = MediaFactory.get_top_rated(media_type, db, limit=top_n)
                if not top_items:
                    print(f"No {label.lower()} in the database.")
                    return
                table = []
                for m in top_items:
                    table.append([m.id, m.title, m.genre, m.artist_or_director,
                                  round(m.average_rating, 2)])
                print(tabulate(table, headers=HEADERS, tablefmt="grid"))
                return

            cache_key = f"recommend:{user.id}:{media_type}"
            cached = cache.get(cache_key)
            if cached:
                logger.debug("Recommendation cache hit: %s", cache_key)
                print(f"\n Recommended {label} (from cache)")
                print(tabulate(cached, headers=HEADERS, tablefmt="grid"))
                return

            fav_genres = profile["fav_genres"]
            fav_artists = profile["fav_artists"]
            fav_genres_from_favorites = profile["fav_genres_from_favorites"]
            fav_artists_from_favorites = profile["fav_artists_from_favorites"]
            genre_avg = profile["genre_avg"]

            already_seen_ids = set()
            for (mid,) in db.query(Review.media_id).filter(Review.user_id == user.id).all():
                already_seen_ids.add(mid)
            for (mid,) in db.query(Favorite.media_id).filter(Favorite.user_id == user.id).all():
                already_seen_ids.add(mid)

            query = db.query(Media).filter(Media.type == media_type)
            if already_seen_ids:
                query = query.filter(~Media.id.in_(already_seen_ids))
            candidates = query.all()

            if not candidates:
                print(f"No new {label.lower()} to recommend. You've seen them all!")
                return

            recommendations = []
            for media in candidates:
                genre_score = 1.0 if media.genre in fav_genres else 0.0
                artist_score = 1.0 if media.artist_or_director in fav_artists else 0.0
                rating_score = media.average_rating / 5.0

                genre_boost = 0.0
                if media.genre in genre_avg and genre_avg[media.genre] >= 4.0:
                    genre_boost = 0.05

                fav_bonus = 0.0
                if media.genre in fav_genres_from_favorites:
                    fav_bonus += 0.05
                if media.artist_or_director in fav_artists_from_favorites:
                    fav_bonus += 0.05

                final_score = (
                    genre_score * 0.35 +
                    artist_score * 0.25 +
                    rating_score * 0.20 +
                    genre_boost +
                    fav_bonus
                )
                recommendations.append((media, final_score))

            recommendations.sort(key=lambda x: x[1], reverse=True)
            logger.info("Recommendations generated for user=%s type=%s candidates=%d",
                         user.username, media_type, len(candidates))

            table = []
            for media, score in recommendations[:top_n]:
                table.append([
                    media.id,
                    media.title,
                    media.genre,
                    media.artist_or_director,
                    round(media.average_rating, 2),
                ])

            if cache:
                cache.set(cache_key, table)

            print(f"\nBased on your activity — Top {top_n} {label} for you")
            print(f"   Favorite genres: {', '.join(fav_genres)}")
            print(f"   Favorite artists: {', '.join(fav_artists)}")
            if profile["review_count"]:
                print(f"   Your avg rating: {round(profile['avg_rating'], 1)}/5 "
                      f"({profile['review_count']} reviews)")
            if profile["favorite_count"]:
                print(f"   Favorited items: {profile['favorite_count']}")
            print()
            print(tabulate(table, headers=HEADERS, tablefmt="grid"))

        finally:
            db.close()
