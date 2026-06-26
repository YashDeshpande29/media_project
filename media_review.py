import argparse
import logging
from models import Base, engine, SessionLocal
from services.auth_service import AuthService
from services.media_service import MediaService
from services.review_service import ReviewService
from services.recommendation_service import RecommendationService
from services.cache_service import CacheService
from seed_large_data import seed_large_data

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler(),
    ],
)
logging.getLogger().handlers[1].setLevel(logging.WARNING)

INT_FIELDS = {
    "duration_minutes", "duration_seconds", "seasons",
    "episodes", "release_year", "listen_count",
}


def main():
    parser = argparse.ArgumentParser(description="Media Review System")
    parser.add_argument("--register", nargs=2, metavar=("username", "password"))
    parser.add_argument("--login", nargs=2, metavar=("username", "password"))
    parser.add_argument("--logout", action="store_true")
    parser.add_argument("--whoami", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--search", metavar="title")
    parser.add_argument("--review", nargs=3, metavar=("media_id", "rating", "comment"))
    parser.add_argument("--favorite", metavar="media_id", type=int,
                        help="Add a media item to your favorites")
    parser.add_argument("--notifications", action="store_true",
                        help="View all unread notifications")
    parser.add_argument("--bulk-review", metavar="file_name")
    parser.add_argument("--recommend", action="store_true")
    parser.add_argument("--type", metavar="media_type")
    parser.add_argument("--seed", action="store_true",
                        help="Populate DB with fake data (users, media, reviews, favorites)")
    parser.add_argument("--top-rated",action="store_true",
                        help="List top-rated media of a type (movie, song, webshow)")
    parser.add_argument(
        "--add", nargs="+", metavar="key=value",
        help='Add media. Example: --add type=movie title="Inception" '
            'genre=Sci-Fi artist_or_director=Nolan duration_minutes=148',
    )

    cache = CacheService()

    args = parser.parse_args()
    if args.register:
        username, password = args.register
        AuthService.register(username, password)

    elif args.login:
        username, password = args.login
        AuthService.login(username, password)
    elif args.logout:
        AuthService.logout()
    elif args.whoami:
        user = AuthService.get_current_user()
        if user:
            print(f"Logged in as: {user.username}")
        else:
            print("No user logged in on this terminal")
    elif args.list:
        MediaService.list_all(cache)
    elif args.search:
        MediaService.search(args.search)
    elif args.review:
        media_id, rating, comment = args.review
        ReviewService.add_review(int(media_id), int(rating), comment)
    elif args.favorite:
        ReviewService.add_favorite(args.favorite)
    elif args.notifications:
        ReviewService.view_notifications()
    elif args.bulk_review:
        ReviewService.bulk_review(args.bulk_review)
    elif args.recommend:
        RecommendationService.recommend(cache=cache)
    elif args.seed:
        seed_large_data()
    elif args.top_rated:
        MediaService.show_top_rated(cache)
            
    elif args.add:
        fields = {}
        for item in args.add:
            key, _, value = item.partition("=")
            if not value:
                print(f"Invalid field format: '{item}'. Use key=value")
                return
            fields[key] = value

        media_type = fields.pop("type", None)
        if not media_type:
            print("Please provide type=movie|song|webshow")
            return

        for key in INT_FIELDS:
            if key in fields:
                try:
                    fields[key] = int(fields[key])
                except ValueError:
                    print(f"'{key}' must be a number")
                    return

        try:
            MediaService.add_media(media_type, **fields)
        except ValueError as e:
            print(f"Validation error: {e}")
    else:
        print("No valid command provided")

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    main()
