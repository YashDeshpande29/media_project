from models.media import Movie, WebShow, Song


class MediaCreator:
    """Base class for creating media items."""

    model_class = None
    label = None

    def validate(self, **kwargs):
        pass

    def create_media(self, **kwargs):
        pass

    def get_genres(self, db):
        rows = db.query(self.model_class.genre).filter(
            self.model_class.genre.isnot(None)
        ).distinct().order_by(self.model_class.genre).all()
        genres = []
        for row in rows:
            genres.append(row[0])
        return genres

    def get_top_rated(self, db, limit=10):
        return db.query(self.model_class).order_by(
            self.model_class.average_rating.desc()
        ).limit(limit).all()



class MovieCreator(MediaCreator):
    model_class = Movie
    label = "Movies"

    def validate(self, **kwargs):
        required_fields = ["title", "genre", "artist_or_director", "duration_minutes"]
        missing = []
        for field in required_fields:
            if field not in kwargs:
                missing.append(field)
        if missing:
            raise ValueError(f"Movie requires: {set(missing)}")
        if kwargs["duration_minutes"] <= 0:
            raise ValueError("duration_minutes must be positive")

    def create_media(self, **kwargs):
        self.validate(**kwargs)
        if "language" not in kwargs:
            kwargs["language"] = "English"
        if "release_year" not in kwargs:
            kwargs["release_year"] = 2025
        return Movie(**kwargs)


class SongCreator(MediaCreator):
    model_class = Song
    label = "Songs"

    def validate(self, **kwargs):
        required_fields = ["title", "genre", "artist_or_director", "duration_seconds"]
        missing = []
        for field in required_fields:
            if field not in kwargs:
                missing.append(field)
        if missing:
            raise ValueError(f"Song requires: {set(missing)}")
        if kwargs["duration_seconds"] <= 0:
            raise ValueError("duration_seconds must be positive")
        if kwargs["duration_seconds"] > 600:
            raise ValueError("Song duration cannot exceed 10 minutes (600s)")

    def create_media(self, **kwargs):
        self.validate(**kwargs)
        if "album" not in kwargs:
            kwargs["album"] = "Single"
        return Song(**kwargs)


class WebShowCreator(MediaCreator):
    model_class = WebShow
    label = "Web Shows"

    def validate(self, **kwargs):
        required_fields = ["title", "genre", "artist_or_director", "seasons", "platform"]
        missing = []
        for field in required_fields:
            if field not in kwargs:
                missing.append(field)
        if missing:
            raise ValueError(f"WebShow requires: {set(missing)}")
        valid_platforms = ["netflix", "prime", "hotstar", "youtube", "hulu", "disney+"]
        if kwargs["platform"].lower() not in valid_platforms:
            raise ValueError(f"Platform must be one of: {set(valid_platforms)}")
        if kwargs["seasons"] <= 0:
            raise ValueError("seasons must be positive")

    def create_media(self, **kwargs):
        self.validate(**kwargs)
        if "episodes" not in kwargs:
            kwargs["episodes"] = kwargs.get("seasons", 1) * 10
        return WebShow(**kwargs)


class MediaFactory:
    """Simple factory that creates the right type of media."""

    _creators = {}

    @classmethod
    def register(cls, media_type, creator):
        cls._creators[media_type.lower()] = creator

    @classmethod
    def get_creator(cls, media_type):
        key = media_type.lower()
        if key in cls._creators:
            return cls._creators[key]
        raise ValueError(
            f"Unsupported media type: '{media_type}'. "
            f"Registered types: {list(cls._creators.keys())}"
        )

    @classmethod
    def create_media(cls, media_type, **kwargs):
        creator = cls.get_creator(media_type)
        return creator.create_media(**kwargs)

    @classmethod
    def get_genres(cls, media_type, db):
        creator = cls.get_creator(media_type)
        return creator.get_genres(db)

    @classmethod
    def get_top_rated(cls, media_type, db, limit=10):
        creator = cls.get_creator(media_type)
        return creator.get_top_rated(db, limit)

    @classmethod
    def get_label(cls, media_type):
        creator = cls.get_creator(media_type)
        return creator.label

    @classmethod
    def registered_types(cls):
        return list(cls._creators.keys())


MediaFactory.register("movie", MovieCreator())
MediaFactory.register("webshow", WebShowCreator())
MediaFactory.register("song", SongCreator())
