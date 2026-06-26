import json
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch, PropertyMock, mock_open, call

from patterns.factory import (
    MovieCreator,
    SongCreator,
    WebShowCreator,
    MediaFactory,
)
from patterns.observer import Observer, RedisNotificationObserver, ReviewSubject
from models.media import Movie, Song, WebShow, Media
from models.user import User
from models.session import Session
from models.review import Review
from models.favorite import Favorite
from services.media_service import MediaService
from services.auth_service import AuthService
from services.cache_service import CacheService
from services.review_service import ReviewService
from services.recommendation_service import RecommendationService


# ── fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def movie_creator():
    return MovieCreator()


@pytest.fixture
def song_creator():
    return SongCreator()


@pytest.fixture
def webshow_creator():
    return WebShowCreator()


@pytest.fixture
def mock_db():
    """Fully mocked SQLAlchemy session with a chainable query API."""
    db = MagicMock()
    db.query.return_value.filter.return_value.distinct.return_value \
        .order_by.return_value.all.return_value = []
    db.query.return_value.order_by.return_value.limit.return_value \
        .all.return_value = []
    db.query.return_value.filter.return_value.all.return_value = []
    return db


@pytest.fixture(autouse=True)
def _reset_factory():
    """Snapshot and restore the factory registry so tests stay isolated."""
    original = dict(MediaFactory._creators)
    yield
    MediaFactory._creators = original


VALID_MOVIE_KWARGS = dict(
    title="Inception",
    genre="Sci-Fi",
    artist_or_director="Christopher Nolan",
    duration_minutes=148,
)

VALID_SONG_KWARGS = dict(
    title="Bohemian Rhapsody",
    genre="Rock",
    artist_or_director="Queen",
    duration_seconds=355,
)

VALID_WEBSHOW_KWARGS = dict(
    title="Stranger Things",
    genre="Sci-Fi",
    artist_or_director="Duffer Brothers",
    seasons=4,
    platform="Netflix",
)


# ═══════════════════════════════════════════════════════════════════════
#  MovieCreator
# ═══════════════════════════════════════════════════════════════════════

class TestMovieCreator:

    def test_validate_passes_with_valid_data(self, movie_creator):
        movie_creator.validate(**VALID_MOVIE_KWARGS)

    def test_validate_raises_on_missing_field(self, movie_creator):
        incomplete = {k: v for k, v in VALID_MOVIE_KWARGS.items() if k != "title"}
        with pytest.raises(ValueError, match="Movie requires"):
            movie_creator.validate(**incomplete)

    def test_validate_raises_on_zero_duration(self, movie_creator):
        bad = {**VALID_MOVIE_KWARGS, "duration_minutes": 0}
        with pytest.raises(ValueError, match="duration_minutes must be positive"):
            movie_creator.validate(**bad)

    def test_validate_raises_on_negative_duration(self, movie_creator):
        bad = {**VALID_MOVIE_KWARGS, "duration_minutes": -5}
        with pytest.raises(ValueError, match="duration_minutes must be positive"):
            movie_creator.validate(**bad)

    @patch("patterns.factory.Movie", autospec=True)
    def test_create_media_returns_movie(self, MockMovie, movie_creator):
        result = movie_creator.create_media(**VALID_MOVIE_KWARGS)
        MockMovie.assert_called_once()
        call_kwargs = MockMovie.call_args[1]
        assert call_kwargs["title"] == "Inception"
        assert call_kwargs["language"] == "English"
        assert call_kwargs["release_year"] == 2025

    @patch("patterns.factory.Movie", autospec=True)
    def test_create_media_respects_explicit_language(self, MockMovie, movie_creator):
        movie_creator.create_media(**VALID_MOVIE_KWARGS, language="Hindi")
        call_kwargs = MockMovie.call_args[1]
        assert call_kwargs["language"] == "Hindi"

    @patch("patterns.factory.Movie", autospec=True)
    def test_create_media_calls_validate(self, MockMovie, movie_creator):
        with patch.object(movie_creator, "validate") as mock_validate:
            movie_creator.create_media(**VALID_MOVIE_KWARGS)
            mock_validate.assert_called_once_with(**VALID_MOVIE_KWARGS)


# ═══════════════════════════════════════════════════════════════════════
#  SongCreator
# ═══════════════════════════════════════════════════════════════════════

class TestSongCreator:

    def test_validate_passes_with_valid_data(self, song_creator):
        song_creator.validate(**VALID_SONG_KWARGS)

    def test_validate_raises_on_missing_field(self, song_creator):
        incomplete = {k: v for k, v in VALID_SONG_KWARGS.items() if k != "genre"}
        with pytest.raises(ValueError, match="Song requires"):
            song_creator.validate(**incomplete)

    def test_validate_raises_on_zero_duration(self, song_creator):
        bad = {**VALID_SONG_KWARGS, "duration_seconds": 0}
        with pytest.raises(ValueError, match="duration_seconds must be positive"):
            song_creator.validate(**bad)

    def test_validate_raises_on_exceeding_max_duration(self, song_creator):
        bad = {**VALID_SONG_KWARGS, "duration_seconds": 601}
        with pytest.raises(ValueError, match="cannot exceed 10 minutes"):
            song_creator.validate(**bad)

    def test_validate_passes_at_boundary_600(self, song_creator):
        exactly_600 = {**VALID_SONG_KWARGS, "duration_seconds": 600}
        song_creator.validate(**exactly_600)

    @patch("patterns.factory.Song", autospec=True)
    def test_create_media_defaults_album_to_single(self, MockSong, song_creator):
        song_creator.create_media(**VALID_SONG_KWARGS)
        call_kwargs = MockSong.call_args[1]
        assert call_kwargs["album"] == "Single"

    @patch("patterns.factory.Song", autospec=True)
    def test_create_media_respects_explicit_album(self, MockSong, song_creator):
        song_creator.create_media(**VALID_SONG_KWARGS, album="Night at the Opera")
        call_kwargs = MockSong.call_args[1]
        assert call_kwargs["album"] == "Night at the Opera"


# ═══════════════════════════════════════════════════════════════════════
#  WebShowCreator
# ═══════════════════════════════════════════════════════════════════════

class TestWebShowCreator:

    def test_validate_passes_with_valid_data(self, webshow_creator):
        webshow_creator.validate(**VALID_WEBSHOW_KWARGS)

    def test_validate_raises_on_missing_field(self, webshow_creator):
        incomplete = {k: v for k, v in VALID_WEBSHOW_KWARGS.items() if k != "platform"}
        with pytest.raises(ValueError, match="WebShow requires"):
            webshow_creator.validate(**incomplete)

    def test_validate_raises_on_invalid_platform(self, webshow_creator):
        bad = {**VALID_WEBSHOW_KWARGS, "platform": "Peacock"}
        with pytest.raises(ValueError, match="Platform must be one of"):
            webshow_creator.validate(**bad)

    @pytest.mark.parametrize("platform", ["Netflix", "PRIME", "hotstar", "YouTube", "hulu", "Disney+"])
    def test_validate_accepts_all_valid_platforms_case_insensitive(self, webshow_creator, platform):
        data = {**VALID_WEBSHOW_KWARGS, "platform": platform}
        webshow_creator.validate(**data)

    def test_validate_raises_on_zero_seasons(self, webshow_creator):
        bad = {**VALID_WEBSHOW_KWARGS, "seasons": 0}
        with pytest.raises(ValueError, match="seasons must be positive"):
            webshow_creator.validate(**bad)

    @patch("patterns.factory.WebShow", autospec=True)
    def test_create_media_defaults_episodes(self, MockWebShow, webshow_creator):
        webshow_creator.create_media(**VALID_WEBSHOW_KWARGS)
        call_kwargs = MockWebShow.call_args[1]
        assert call_kwargs["episodes"] == 40  # 4 seasons * 10

    @patch("patterns.factory.WebShow", autospec=True)
    def test_create_media_respects_explicit_episodes(self, MockWebShow, webshow_creator):
        webshow_creator.create_media(**VALID_WEBSHOW_KWARGS, episodes=32)
        call_kwargs = MockWebShow.call_args[1]
        assert call_kwargs["episodes"] == 32


# ═══════════════════════════════════════════════════════════════════════
#  MediaCreator base-class DB methods (tested via MovieCreator)
# ═══════════════════════════════════════════════════════════════════════

class TestMediaCreatorDBMethods:

    def test_get_genres_returns_flat_list(self, movie_creator, mock_db):
        mock_db.query.return_value.filter.return_value.distinct.return_value \
            .order_by.return_value.all.return_value = [("Action",), ("Drama",)]

        result = movie_creator.get_genres(mock_db)

        assert result == ["Action", "Drama"]
        mock_db.query.assert_called_once_with(Movie.genre)

    def test_get_genres_empty(self, movie_creator, mock_db):
        mock_db.query.return_value.filter.return_value.distinct.return_value \
            .order_by.return_value.all.return_value = []

        assert movie_creator.get_genres(mock_db) == []

    def test_get_top_rated_uses_default_limit(self, movie_creator, mock_db):
        sentinel = [MagicMock(), MagicMock()]
        mock_db.query.return_value.order_by.return_value.limit.return_value \
            .all.return_value = sentinel

        result = movie_creator.get_top_rated(mock_db)

        assert result is sentinel
        mock_db.query.return_value.order_by.return_value.limit.assert_called_once_with(10)

    def test_get_top_rated_custom_limit(self, movie_creator, mock_db):
        movie_creator.get_top_rated(mock_db, limit=5)
        mock_db.query.return_value.order_by.return_value.limit.assert_called_once_with(5)




# ═══════════════════════════════════════════════════════════════════════
#  MediaFactory
# ═══════════════════════════════════════════════════════════════════════

class TestMediaFactory:

    def test_registered_types_contains_defaults(self):
        types = MediaFactory.registered_types()
        assert "movie" in types
        assert "song" in types
        assert "webshow" in types

    def test_register_adds_new_type(self):
        mock_creator = MagicMock()
        MediaFactory.register("podcast", mock_creator)
        assert "podcast" in MediaFactory.registered_types()

    def test_register_is_case_insensitive(self):
        mock_creator = MagicMock()
        MediaFactory.register("PodCast", mock_creator)
        assert "podcast" in MediaFactory.registered_types()

    def test_get_creator_returns_correct_instance(self):
        creator = MediaFactory.get_creator("movie")
        assert isinstance(creator, MovieCreator)

    def test_get_creator_case_insensitive(self):
        creator = MediaFactory.get_creator("MOVIE")
        assert isinstance(creator, MovieCreator)

    def test_get_creator_raises_for_unknown_type(self):
        with pytest.raises(ValueError, match="Unsupported media type"):
            MediaFactory.get_creator("podcast_unknown")

    def test_get_label(self):
        assert MediaFactory.get_label("movie") == "Movies"
        assert MediaFactory.get_label("song") == "Songs"
        assert MediaFactory.get_label("webshow") == "Web Shows"

    @patch.object(MovieCreator, "create_media")
    def test_create_media_delegates_to_creator(self, mock_create):
        mock_create.return_value = MagicMock(spec=Movie)
        result = MediaFactory.create_media("movie", **VALID_MOVIE_KWARGS)

        mock_create.assert_called_once_with(**VALID_MOVIE_KWARGS)
        assert result is mock_create.return_value

    @patch.object(MovieCreator, "get_genres")
    def test_get_genres_delegates(self, mock_get_genres):
        mock_db = MagicMock()
        mock_get_genres.return_value = ["Action"]
        result = MediaFactory.get_genres("movie", mock_db)

        mock_get_genres.assert_called_once_with(mock_db)
        assert result == ["Action"]

    @patch.object(SongCreator, "get_top_rated")
    def test_get_top_rated_delegates(self, mock_top):
        mock_db = MagicMock()
        sentinel = [MagicMock()]
        mock_top.return_value = sentinel
        result = MediaFactory.get_top_rated("song", mock_db, limit=3)

        mock_top.assert_called_once_with(mock_db, 3)
        assert result is sentinel



# Additional tests for error handling, session, logging, and cache

def test_factory_unknown_type():
    factory = MediaFactory()
    with pytest.raises(ValueError, match="Unsupported media type"):
        factory.create_media("unknown", foo="bar")

@patch("services.media_service.SessionLocal")
def test_add_media_commits_and_logs(mock_sessionlocal):
    mock_session = MagicMock()
    mock_sessionlocal.return_value = mock_session
    with patch("services.media_service.logger") as mock_logger:
        MediaService.add_media(
            "movie",
            title="Test",
            genre="Drama",
            artist_or_director="Someone",
            duration_minutes=120,
        )
        mock_session.add.assert_called()
        mock_session.commit.assert_called()
        mock_logger.info.assert_called()

@patch("services.media_service.CacheService")
def test_list_all_cache_hit(mock_cache_cls):
    mock_cache = MagicMock()
    mock_cache.get.return_value = [[1, "movie", "Test", "Drama", "Someone", 2025, 0, 0, "120min, English"]]
    mock_cache_cls.return_value = mock_cache
    with patch("builtins.input", return_value="1"):
        MediaService.list_all(cache=mock_cache)
        mock_cache.get.assert_called()

@patch("services.media_service.SessionLocal")
def test_list_all_db_query(mock_sessionlocal):
    mock_session = MagicMock()
    mock_sessionlocal.return_value = mock_session
    mock_session.query.return_value.limit.return_value.all.return_value = []
    with patch("builtins.input", return_value="1"):
        MediaService.list_all(cache=None)
        mock_session.query.assert_called()

# Test logging/output for invalid choice
@patch("builtins.input", return_value="99")
def test_list_all_invalid_choice(mock_input):
    result = MediaService.list_all(cache=None)
    assert result is None


# ═══════════════════════════════════════════════════════════════════════
#  CacheService
# ═══════════════════════════════════════════════════════════════════════

class TestCacheService:

    @patch("services.cache_service.redis.Redis")
    def test_init_enabled_when_redis_available(self, mock_redis_cls):
        mock_client = MagicMock()
        mock_redis_cls.return_value = mock_client
        cache = CacheService()
        assert cache.enabled is True
        mock_client.ping.assert_called_once()

    @patch("services.cache_service.redis.Redis")
    def test_init_disabled_when_redis_unavailable(self, mock_redis_cls):
        mock_redis_cls.return_value.ping.side_effect = Exception("Connection refused")
        cache = CacheService()
        assert cache.enabled is False

    def test_get_returns_none_when_disabled(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = False
        assert cache.get("any_key") is None

    def test_get_returns_none_on_cache_miss(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.get.return_value = None
        assert cache.get("missing") is None

    def test_get_returns_deserialized_data_on_hit(self, capsys):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.get.return_value = json.dumps({"hello": "world"})
        result = cache.get("hit_key")
        assert result == {"hello": "world"}
        output = capsys.readouterr().out
        assert "hit_key" in output

    def test_get_returns_none_on_exception(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.get.side_effect = Exception("boom")
        assert cache.get("key") is None

    def test_set_does_nothing_when_disabled(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = False
        cache.client = MagicMock()
        cache.set("k", "v")
        cache.client.setex.assert_not_called()

    def test_set_calls_setex_with_ttl(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.set("k", [1, 2], ttl=60)
        cache.client.setex.assert_called_once_with("k", 60, json.dumps([1, 2]))

    def test_set_swallows_exception(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.setex.side_effect = Exception("fail")
        cache.set("k", "v")

    def test_delete_does_nothing_when_disabled(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = False
        cache.client = MagicMock()
        cache.delete("k")
        cache.client.delete.assert_not_called()

    def test_delete_calls_client_delete(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.delete("k")
        cache.client.delete.assert_called_once_with("k")

    def test_delete_swallows_exception(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.delete.side_effect = Exception("fail")
        cache.delete("k")

    def test_delete_pattern_does_nothing_when_disabled(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = False
        cache.client = MagicMock()
        cache.delete_pattern("*")
        cache.client.scan_iter.assert_not_called()

    def test_delete_pattern_deletes_matching_keys(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.scan_iter.return_value = ["k1", "k2"]
        cache.delete_pattern("k*")
        cache.client.delete.assert_called_once_with("k1", "k2")

    def test_delete_pattern_no_matching_keys(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.scan_iter.return_value = []
        cache.delete_pattern("none:*")
        cache.client.delete.assert_not_called()

    def test_delete_pattern_swallows_exception(self):
        cache = CacheService.__new__(CacheService)
        cache.enabled = True
        cache.client = MagicMock()
        cache.client.scan_iter.side_effect = Exception("fail")
        cache.delete_pattern("k*")


# ═══════════════════════════════════════════════════════════════════════
#  AuthService
# ═══════════════════════════════════════════════════════════════════════

class TestAuthService:

    def test_hash_and_verify_password(self):
        hashed = AuthService.hash_password("secret123")
        assert hashed != "secret123"
        assert AuthService.verify_password("secret123", hashed) is True
        assert AuthService.verify_password("wrong", hashed) is False

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=9999)
    @patch("services.auth_service.SessionLocal")
    def test_register_new_user(self, mock_sl, mock_pid, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.first.return_value = None
        AuthService.register("alice", "pass")
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()
        assert "registered successfully" in capsys.readouterr().out

    @patch("services.auth_service.SessionLocal")
    def test_register_duplicate_username(self, mock_sl, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.first.return_value = MagicMock()
        AuthService.register("alice", "pass")
        mock_db.add.assert_not_called()
        assert "already exists" in capsys.readouterr().out

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.SessionLocal")
    def test_login_user_not_found(self, mock_sl, mock_pid, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.first.return_value = None
        AuthService.login("ghost", "pass")
        assert "User not found" in capsys.readouterr().out

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.AuthService.verify_password", return_value=False)
    @patch("services.auth_service.SessionLocal")
    def test_login_invalid_password(self, mock_sl, mock_verify, mock_pid, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_user = MagicMock()
        mock_user.password_hash = "hashed"
        mock_db.query.return_value.filter_by.return_value.first.return_value = mock_user
        AuthService.login("alice", "wrong")
        assert "Invalid password" in capsys.readouterr().out

    @patch("services.cache_service.CacheService.__init__", return_value=None)
    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.AuthService.verify_password", return_value=True)
    @patch("services.auth_service.SessionLocal")
    def test_login_success_no_existing_session(self, mock_sl, mock_verify, mock_pid, mock_cache_init, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_user = MagicMock()
        mock_user.username = "alice"
        mock_user.id = 1
        mock_user.password_hash = "hashed"

        def side_effect_filter_by(**kwargs):
            result = MagicMock()
            if "username" in kwargs:
                result.first.return_value = mock_user
            else:
                result.first.return_value = None
            return result

        mock_db.query.return_value.filter_by.side_effect = side_effect_filter_by

        AuthService.login("alice", "pass")
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()
        assert "Logged in as alice" in capsys.readouterr().out

    @patch("services.cache_service.redis.Redis")
    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.AuthService.verify_password", return_value=True)
    @patch("services.auth_service.SessionLocal")
    def test_login_with_pending_notifications(self, mock_sl, mock_verify, mock_pid, mock_redis_cls, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_user = MagicMock()
        mock_user.username = "alice"
        mock_user.id = 1
        mock_user.password_hash = "hashed"

        def side_effect_filter_by(**kwargs):
            result = MagicMock()
            if "username" in kwargs:
                result.first.return_value = mock_user
            else:
                result.first.return_value = None
            return result

        mock_db.query.return_value.filter_by.side_effect = side_effect_filter_by
        mock_client = MagicMock()
        mock_client.llen.return_value = 3
        mock_redis_cls.return_value = mock_client

        AuthService.login("alice", "pass")
        out = capsys.readouterr().out
        assert "3 unread notification" in out

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.SessionLocal")
    def test_get_current_user_no_session(self, mock_sl, mock_pid):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.first.return_value = None
        assert AuthService.get_current_user() is None

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.SessionLocal")
    def test_get_current_user_expired_session(self, mock_sl, mock_pid):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_session = MagicMock()
        mock_session.expires_at = datetime.utcnow() - timedelta(hours=1)
        mock_db.query.return_value.filter_by.return_value.first.return_value = mock_session
        assert AuthService.get_current_user() is None
        mock_db.delete.assert_called_once_with(mock_session)
        mock_db.commit.assert_called_once()

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.SessionLocal")
    def test_get_current_user_valid_session(self, mock_sl, mock_pid):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_session = MagicMock()
        mock_session.expires_at = datetime.utcnow() + timedelta(hours=1)
        mock_session.user = MagicMock(username="bob")
        mock_db.query.return_value.filter_by.return_value.first.return_value = mock_session
        user = AuthService.get_current_user()
        assert user.username == "bob"

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.SessionLocal")
    def test_logout_no_session(self, mock_sl, mock_pid, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.first.return_value = None
        AuthService.logout()
        assert "No active session" in capsys.readouterr().out

    @patch("services.auth_service.AuthService._get_terminal_pid", return_value=1234)
    @patch("services.auth_service.SessionLocal")
    def test_logout_success(self, mock_sl, mock_pid, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_session = MagicMock()
        mock_db.query.return_value.filter_by.return_value.first.return_value = mock_session
        AuthService.logout()
        mock_db.delete.assert_called_once_with(mock_session)
        mock_db.commit.assert_called_once()
        assert "Logged out successfully" in capsys.readouterr().out


# ═══════════════════════════════════════════════════════════════════════
#  Observer Pattern
# ═══════════════════════════════════════════════════════════════════════

class TestObserverPattern:

    def test_base_observer_notify_does_nothing(self):
        obs = Observer()
        obs.notify(1, 2, "user")

    def test_review_subject_attach_and_notify(self):
        subject = ReviewSubject()
        mock_obs = MagicMock(spec=Observer)
        subject.attach(mock_obs)
        subject.notify(42, 1, "alice", rating=5, comment="great")
        mock_obs.notify.assert_called_once_with(42, 1, "alice", 5, "great")

    def test_review_subject_detach(self):
        subject = ReviewSubject()
        mock_obs = MagicMock(spec=Observer)
        subject.attach(mock_obs)
        subject.detach(mock_obs)
        subject.notify(42, 1, "alice")
        mock_obs.notify.assert_not_called()

    def test_review_subject_multiple_observers(self):
        subject = ReviewSubject()
        obs1 = MagicMock(spec=Observer)
        obs2 = MagicMock(spec=Observer)
        subject.attach(obs1)
        subject.attach(obs2)
        subject.notify(1, 1, "user")
        obs1.notify.assert_called_once()
        obs2.notify.assert_called_once()

    def test_review_subject_bulk_notify(self):
        subject = ReviewSubject()
        mock_obs = MagicMock()
        mock_obs.bulk_notify = MagicMock()
        subject.attach(mock_obs)
        reviews = [(1, 5, "great"), (2, 4, "good")]
        subject.bulk_notify(reviews, 1, "alice")
        mock_obs.bulk_notify.assert_called_once_with(reviews, 1, "alice")

    def test_review_subject_bulk_notify_skips_observer_without_method(self):
        subject = ReviewSubject()
        mock_obs = MagicMock(spec=Observer)
        del mock_obs.bulk_notify
        subject.attach(mock_obs)
        subject.bulk_notify([(1, 5, "x")], 1, "alice")

    @patch("patterns.observer.CacheService")
    @patch("patterns.observer.SessionLocal")
    def test_redis_observer_notify_no_favorites(self, mock_sl, mock_cache_cls):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.filter.return_value.all.return_value = []
        mock_cache = MagicMock()
        mock_cache.enabled = True
        mock_cache_cls.return_value = mock_cache

        obs = RedisNotificationObserver()
        obs.notify(42, 1, "alice", rating=5, comment="wow")
        mock_cache.client.rpush.assert_not_called()

    @patch("patterns.observer.CacheService")
    @patch("patterns.observer.SessionLocal")
    def test_redis_observer_notify_with_favorites(self, mock_sl, mock_cache_cls):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db

        fav1 = MagicMock()
        fav1.user_id = 2
        fav2 = MagicMock()
        fav2.user_id = 3
        mock_db.query.return_value.filter_by.return_value.filter.return_value.all.return_value = [fav1, fav2]

        mock_media = MagicMock()
        mock_media.title = "Inception"
        mock_media.type = "movie"
        mock_db.query.return_value.filter_by.return_value.first.return_value = mock_media

        mock_cache = MagicMock()
        mock_cache.enabled = True
        mock_cache_cls.return_value = mock_cache

        obs = RedisNotificationObserver()
        obs.notify(42, 1, "alice", rating=5, comment="wow")
        assert mock_cache.client.rpush.call_count == 2

    @patch("patterns.observer.CacheService")
    @patch("patterns.observer.SessionLocal")
    def test_redis_observer_notify_cache_disabled(self, mock_sl, mock_cache_cls):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        fav = MagicMock()
        fav.user_id = 2
        mock_db.query.return_value.filter_by.return_value.filter.return_value.all.return_value = [fav]
        mock_media = MagicMock()
        mock_media.title = "Test"
        mock_media.type = "movie"
        mock_db.query.return_value.filter_by.return_value.first.return_value = mock_media

        mock_cache = MagicMock()
        mock_cache.enabled = False
        mock_cache_cls.return_value = mock_cache

        obs = RedisNotificationObserver()
        obs.notify(42, 1, "alice", rating=5)
        mock_cache.client.rpush.assert_not_called()

    @patch("patterns.observer.CacheService")
    @patch("patterns.observer.SessionLocal")
    def test_redis_observer_notify_no_media_found(self, mock_sl, mock_cache_cls):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        fav = MagicMock()
        fav.user_id = 2
        mock_db.query.return_value.filter_by.return_value.filter.return_value.all.return_value = [fav]
        mock_db.query.return_value.filter_by.return_value.first.return_value = None

        mock_cache = MagicMock()
        mock_cache.enabled = True
        mock_cache_cls.return_value = mock_cache

        obs = RedisNotificationObserver()
        obs.notify(42, 1, "alice")
        assert mock_cache.client.rpush.call_count == 1
        payload = json.loads(mock_cache.client.rpush.call_args[0][1])
        assert "Media #42" in payload["message"]

    @patch("patterns.observer.CacheService")
    @patch("patterns.observer.SessionLocal")
    def test_redis_observer_bulk_notify_cache_disabled(self, mock_sl, mock_cache_cls):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache = MagicMock()
        mock_cache.enabled = False
        mock_cache_cls.return_value = mock_cache

        obs = RedisNotificationObserver()
        obs.bulk_notify([(1, 5, "great")], 1, "alice")
        mock_db.query.assert_not_called()

    @patch("patterns.observer.CacheService")
    @patch("patterns.observer.SessionLocal")
    def test_redis_observer_bulk_notify_no_favorites(self, mock_sl, mock_cache_cls):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache = MagicMock()
        mock_cache.enabled = True
        mock_cache_cls.return_value = mock_cache
        mock_db.query.return_value.filter.return_value.filter.return_value.all.return_value = []

        obs = RedisNotificationObserver()
        obs.bulk_notify([(1, 5, "great")], 1, "alice")
        mock_cache.client.pipeline.assert_not_called()

    @patch("patterns.observer.CacheService")
    @patch("patterns.observer.SessionLocal")
    def test_redis_observer_bulk_notify_sends_pipeline(self, mock_sl, mock_cache_cls):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache = MagicMock()
        mock_cache.enabled = True
        mock_cache_cls.return_value = mock_cache

        fav = MagicMock()
        fav.media_id = 1
        fav.user_id = 2
        mock_db.query.return_value.filter.return_value.filter.return_value.all.return_value = [fav]

        mock_media = MagicMock()
        mock_media.id = 1
        mock_media.title = "Movie1"
        mock_media.type = "movie"
        mock_db.query.return_value.filter.return_value.all.return_value = [mock_media]

        mock_pipe = MagicMock()
        mock_cache.client.pipeline.return_value = mock_pipe

        obs = RedisNotificationObserver()
        obs.bulk_notify([(1, 5, "great")], 99, "bob")
        mock_pipe.rpush.assert_called()
        mock_pipe.execute.assert_called_once()


# ═══════════════════════════════════════════════════════════════════════
#  ReviewService
# ═══════════════════════════════════════════════════════════════════════

class TestReviewService:

    @patch("services.review_service.AuthService")
    def test_add_review_not_logged_in(self, mock_auth, capsys):
        mock_auth.get_current_user.return_value = None
        ReviewService.add_review(1, 5, "great")
        assert "login first" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.ReviewSubject")
    @patch("services.review_service.RedisNotificationObserver")
    @patch("services.review_service.SessionLocal")
    @patch("services.review_service.AuthService")
    def test_add_review_media_not_found(self, mock_auth, mock_sl, mock_obs, mock_subj, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.first.return_value = None
        ReviewService.add_review(999, 5, "great")
        assert "Media not found" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.ReviewSubject")
    @patch("services.review_service.RedisNotificationObserver")
    @patch("services.review_service.SessionLocal")
    @patch("services.review_service.AuthService")
    def test_add_review_new_review(self, mock_auth, mock_sl, mock_obs, mock_subj, mock_cache, capsys):
        user = MagicMock(id=1, username="alice")
        mock_auth.get_current_user.return_value = user
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_media = MagicMock()

        call_count = [0]
        def filter_by_side_effect(**kwargs):
            call_count[0] += 1
            result = MagicMock()
            if call_count[0] == 1:
                result.first.return_value = mock_media
            else:
                result.first.return_value = None
            return result

        mock_db.query.return_value.filter_by.side_effect = filter_by_side_effect
        mock_db.query.return_value.filter.return_value.scalar.return_value = 4.5

        ReviewService.add_review(1, 5, "awesome")
        mock_db.add.assert_called()
        assert "added successfully" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.ReviewSubject")
    @patch("services.review_service.RedisNotificationObserver")
    @patch("services.review_service.SessionLocal")
    @patch("services.review_service.AuthService")
    def test_add_review_updates_existing(self, mock_auth, mock_sl, mock_obs, mock_subj, mock_cache, capsys):
        user = MagicMock(id=1, username="alice")
        mock_auth.get_current_user.return_value = user
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_media = MagicMock()
        existing_review = MagicMock()

        call_count = [0]
        def filter_by_side_effect(**kwargs):
            call_count[0] += 1
            result = MagicMock()
            if call_count[0] == 1:
                result.first.return_value = mock_media
            else:
                result.first.return_value = existing_review
            return result

        mock_db.query.return_value.filter_by.side_effect = filter_by_side_effect
        mock_db.query.return_value.filter.return_value.scalar.return_value = 3.5

        ReviewService.add_review(1, 4, "updated comment")
        assert existing_review.rating == 4
        assert existing_review.comment == "updated comment"
        assert "updated successfully" in capsys.readouterr().out

    @patch("services.review_service.AuthService")
    def test_add_favorite_not_logged_in(self, mock_auth, capsys):
        mock_auth.get_current_user.return_value = None
        ReviewService.add_favorite(1)
        assert "login first" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.SessionLocal")
    @patch("services.review_service.AuthService")
    def test_add_favorite_media_not_found(self, mock_auth, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1)
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter_by.return_value.first.return_value = None
        ReviewService.add_favorite(999)
        assert "Media not found" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.SessionLocal")
    @patch("services.review_service.AuthService")
    def test_add_favorite_already_exists(self, mock_auth, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1)
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_media = MagicMock(title="Inception")
        existing_fav = MagicMock()

        call_count = [0]
        def filter_by_side_effect(**kwargs):
            call_count[0] += 1
            result = MagicMock()
            if call_count[0] == 1:
                result.first.return_value = mock_media
            else:
                result.first.return_value = existing_fav
            return result

        mock_db.query.return_value.filter_by.side_effect = filter_by_side_effect
        ReviewService.add_favorite(1)
        assert "Already in favorites" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.SessionLocal")
    @patch("services.review_service.AuthService")
    def test_add_favorite_success(self, mock_auth, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1)
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_media = MagicMock(title="Inception")

        call_count = [0]
        def filter_by_side_effect(**kwargs):
            call_count[0] += 1
            result = MagicMock()
            if call_count[0] == 1:
                result.first.return_value = mock_media
            else:
                result.first.return_value = None
            return result

        mock_db.query.return_value.filter_by.side_effect = filter_by_side_effect
        mock_cache_inst = MagicMock()
        mock_cache.return_value = mock_cache_inst

        ReviewService.add_favorite(1)
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()
        assert "Inception" in capsys.readouterr().out

    @patch("services.review_service.AuthService")
    def test_view_notifications_not_logged_in(self, mock_auth, capsys):
        mock_auth.get_current_user.return_value = None
        ReviewService.view_notifications()
        assert "login first" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.AuthService")
    def test_view_notifications_redis_disabled(self, mock_auth, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1)
        mock_cache_inst = MagicMock()
        mock_cache_inst.enabled = False
        mock_cache.return_value = mock_cache_inst
        ReviewService.view_notifications()
        assert "require Redis" in capsys.readouterr().out

    @patch("services.review_service.CacheService")
    @patch("services.review_service.AuthService")
    def test_view_notifications_with_existing_then_keyboard_interrupt(self, mock_auth, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1)
        mock_cache_inst = MagicMock()
        mock_cache_inst.enabled = True
        notif = json.dumps({"message": "alice reviewed movie"})
        mock_cache_inst.client.lrange.return_value = [notif]
        mock_cache_inst.client.blpop.side_effect = KeyboardInterrupt()
        mock_cache.return_value = mock_cache_inst

        ReviewService.view_notifications()
        out = capsys.readouterr().out
        assert "1 unread notification" in out
        assert "Stopped listening" in out

    def test_format_notification_invalid_json(self):
        result = ReviewService._format_notification("not-json")
        assert result == "not-json"

    def test_format_notification_with_reviewer_and_title(self):
        raw = json.dumps({
            "reviewer": "alice",
            "media_title": "Inception",
            "rating": 5,
            "comment": "amazing",
        })
        result = ReviewService._format_notification(raw)
        assert 'alice reviewed "Inception"' in result
        assert "5/5" in result
        assert "amazing" in result

    def test_format_notification_with_message_key(self):
        raw = json.dumps({"media_id": 1, "message": "some \u2014 text \u2192 here"})
        result = ReviewService._format_notification(raw)
        assert "some - text -> here" in result

    def test_format_notification_fallback(self):
        raw = json.dumps({"media_id": 42})
        result = ReviewService._format_notification(raw)
        assert "Media #42" in result

    def test_format_notification_reviewer_without_rating(self):
        raw = json.dumps({"reviewer": "bob", "media_title": "Song1"})
        result = ReviewService._format_notification(raw)
        assert 'bob reviewed "Song1"' in result
        assert "/5" not in result

    @patch("services.review_service.SessionLocal")
    def test_process_chunk_success(self, mock_sl):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = [
            (1, 4.5)
        ]
        mock_media = MagicMock()
        mock_media.id = 1
        mock_db.query.return_value.filter.return_value.all.return_value = [mock_media]

        ReviewService._process_chunk([(1, 5, "great")], user_id=1, thread_num=1)
        mock_db.add_all.assert_called_once()
        assert mock_db.commit.call_count == 2
        assert mock_media.average_rating == 4.5

    @patch("services.review_service.SessionLocal")
    def test_process_chunk_exception_rollback(self, mock_sl):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_db.add_all.side_effect = Exception("DB error")

        ReviewService._process_chunk([(1, 5, "x")], user_id=1, thread_num=1)
        mock_db.rollback.assert_called_once()

    @patch("services.review_service.AuthService")
    def test_bulk_review_not_logged_in(self, mock_auth, capsys):
        mock_auth.get_current_user.return_value = None
        ReviewService.bulk_review("reviews.csv")
        assert "login first" in capsys.readouterr().out

    @patch("services.review_service.AuthService")
    def test_bulk_review_file_not_found(self, mock_auth, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        ReviewService.bulk_review("nonexistent.csv")
        assert "CSV file not found" in capsys.readouterr().out

    @patch("services.review_service.ReviewSubject")
    @patch("services.review_service.RedisNotificationObserver")
    @patch("services.review_service.CacheService")
    @patch("services.review_service.ReviewService._process_chunk")
    @patch("builtins.open", new_callable=mock_open,
           read_data="media_id,rating,comment\n1,5,great\n2,3,ok\n")
    @patch("services.review_service.AuthService")
    def test_bulk_review_success(self, mock_auth, mock_file, mock_chunk, mock_cache, mock_obs, mock_subj, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        ReviewService.bulk_review("reviews.csv", num_threads=1)
        out = capsys.readouterr().out
        assert "2 reviews processed" in out

    @patch("services.review_service.ReviewSubject")
    @patch("services.review_service.RedisNotificationObserver")
    @patch("services.review_service.CacheService")
    @patch("services.review_service.ReviewService._process_chunk")
    @patch("builtins.open", new_callable=mock_open,
           read_data="media_id,rating,comment\n1,0,bad_rating\n2,6,over_limit\n")
    @patch("services.review_service.AuthService")
    def test_bulk_review_no_valid_rows(self, mock_auth, mock_file, mock_chunk, mock_cache, mock_obs, mock_subj, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        ReviewService.bulk_review("reviews.csv", num_threads=1)
        assert "No valid reviews" in capsys.readouterr().out


# ═══════════════════════════════════════════════════════════════════════
#  RecommendationService
# ═══════════════════════════════════════════════════════════════════════

class TestRecommendationService:

    @patch("services.recommendation_service.AuthService")
    def test_recommend_not_logged_in(self, mock_auth, capsys):
        mock_auth.get_current_user.return_value = None
        RecommendationService.recommend()
        assert "login first" in capsys.readouterr().out

    @patch("services.recommendation_service.CacheService")
    @patch("services.recommendation_service.SessionLocal")
    @patch("builtins.input", return_value="99")
    @patch("services.recommendation_service.AuthService")
    def test_recommend_invalid_choice(self, mock_auth, mock_input, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        RecommendationService.recommend()
        assert "Invalid choice" in capsys.readouterr().out

    @patch("services.recommendation_service.CacheService")
    @patch("services.recommendation_service.SessionLocal")
    @patch("builtins.input", return_value="1")
    @patch("services.recommendation_service.AuthService")
    def test_recommend_no_profile_fallback_top_rated(self, mock_auth, mock_input, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache_inst = MagicMock()
        mock_cache_inst.get.return_value = None
        mock_cache.return_value = mock_cache_inst

        mock_db.query.return_value.join.return_value.filter.return_value.all.return_value = []

        mock_media = MagicMock()
        mock_media.id = 1
        mock_media.title = "Top Movie"
        mock_media.genre = "Action"
        mock_media.artist_or_director = "Director"
        mock_media.average_rating = 4.8

        with patch.object(MediaFactory, "get_top_rated", return_value=[mock_media]):
            RecommendationService.recommend(cache=mock_cache_inst)
        out = capsys.readouterr().out
        assert "top-rated" in out.lower() or "Top Movie" in out

    @patch("services.recommendation_service.CacheService")
    @patch("services.recommendation_service.SessionLocal")
    @patch("builtins.input", return_value="1")
    @patch("services.recommendation_service.AuthService")
    def test_recommend_no_profile_no_media(self, mock_auth, mock_input, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache_inst = MagicMock()
        mock_cache_inst.get.return_value = None
        mock_cache.return_value = mock_cache_inst

        mock_db.query.return_value.join.return_value.filter.return_value.all.return_value = []

        with patch.object(MediaFactory, "get_top_rated", return_value=[]):
            RecommendationService.recommend(cache=mock_cache_inst)
        assert "No" in capsys.readouterr().out

    @patch("services.recommendation_service.CacheService")
    @patch("services.recommendation_service.SessionLocal")
    @patch("builtins.input", return_value="1")
    @patch("services.recommendation_service.AuthService")
    def test_recommend_cache_hit(self, mock_auth, mock_input, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache_inst = MagicMock()
        mock_cache.return_value = mock_cache_inst

        mock_db.query.return_value.join.return_value.filter.return_value.all.side_effect = [
            [(5, "Action", "Dir1")],
            [("Action", "Dir1")],
        ]
        cached_table = [[1, "Cached Movie", "Action", "Dir1", 4.5]]
        mock_cache_inst.get.return_value = cached_table

        RecommendationService.recommend(cache=mock_cache_inst)
        out = capsys.readouterr().out
        assert "cache" in out.lower() or "Cached Movie" in out

    @patch("services.recommendation_service.CacheService")
    @patch("services.recommendation_service.SessionLocal")
    @patch("builtins.input", return_value="1")
    @patch("services.recommendation_service.AuthService")
    def test_recommend_full_scoring(self, mock_auth, mock_input, mock_sl, mock_cache, capsys):
        user = MagicMock(id=1, username="alice")
        mock_auth.get_current_user.return_value = user
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache_inst = MagicMock()
        mock_cache_inst.get.return_value = None
        mock_cache.return_value = mock_cache_inst

        mock_db.query.return_value.join.return_value.filter.return_value.all.side_effect = [
            [(5, "Action", "Nolan"), (4, "Action", "Spielberg")],
            [("Action", "Nolan")],
        ]

        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [(10,)],
            [(20,)],
        ]

        candidate = MagicMock()
        candidate.id = 99
        candidate.title = "New Action Movie"
        candidate.genre = "Action"
        candidate.artist_or_director = "Nolan"
        candidate.average_rating = 4.5
        candidate.type = "movie"

        mock_db.query.return_value.filter.return_value.filter.return_value.all.return_value = [candidate]
        mock_db.query.return_value.filter.return_value.all.return_value = [candidate]

        with patch.object(RecommendationService, "_build_profile", return_value={
            "fav_genres": {"Action"},
            "fav_artists": {"Nolan"},
            "fav_genres_from_favorites": {"Action"},
            "fav_artists_from_favorites": {"Nolan"},
            "genre_avg": {"Action": 4.5},
            "avg_rating": 4.5,
            "review_count": 2,
            "favorite_count": 1,
        }):
            RecommendationService.recommend(cache=mock_cache_inst)

        out = capsys.readouterr().out
        assert "New Action Movie" in out or "Based on your activity" in out

    @patch("services.recommendation_service.CacheService")
    @patch("services.recommendation_service.SessionLocal")
    @patch("builtins.input", return_value="1")
    @patch("services.recommendation_service.AuthService")
    def test_recommend_no_candidates(self, mock_auth, mock_input, mock_sl, mock_cache, capsys):
        mock_auth.get_current_user.return_value = MagicMock(id=1, username="alice")
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache_inst = MagicMock()
        mock_cache_inst.get.return_value = None
        mock_cache.return_value = mock_cache_inst

        with patch.object(RecommendationService, "_build_profile", return_value={
            "fav_genres": {"Action"},
            "fav_artists": {"Nolan"},
            "fav_genres_from_favorites": set(),
            "fav_artists_from_favorites": set(),
            "genre_avg": {},
            "avg_rating": 4.0,
            "review_count": 1,
            "favorite_count": 0,
        }):
            mock_db.query.return_value.filter.return_value.all.return_value = [(1,)]
            mock_db.query.return_value.filter.return_value.filter.return_value.all.return_value = []

            RecommendationService.recommend(cache=mock_cache_inst)

        assert "seen them all" in capsys.readouterr().out

    def test_build_profile_no_data(self):
        mock_db = MagicMock()
        mock_db.query.return_value.join.return_value.filter.return_value.all.side_effect = [[], []]
        result = RecommendationService._build_profile(mock_db, user_id=1)
        assert result is None

    def test_build_profile_with_reviews_and_favorites(self):
        mock_db = MagicMock()
        mock_db.query.return_value.join.return_value.filter.return_value.all.side_effect = [
            [(5, "Action", "Nolan"), (4, "Drama", "Spielberg"), (3, None, None)],
            [("Action", "Nolan"), (None, None)],
        ]
        profile = RecommendationService._build_profile(mock_db, user_id=1)
        assert profile is not None
        assert "Action" in profile["fav_genres"]
        assert profile["review_count"] == 3
        assert profile["favorite_count"] == 2
        assert profile["avg_rating"] == 4.0

    def test_build_profile_favorites_only(self):
        mock_db = MagicMock()
        mock_db.query.return_value.join.return_value.filter.return_value.all.side_effect = [
            [],
            [("Comedy", "Tarantino")],
        ]
        profile = RecommendationService._build_profile(mock_db, user_id=1)
        assert profile is not None
        assert "Comedy" in profile["fav_genres"]
        assert "Tarantino" in profile["fav_artists"]
        assert profile["review_count"] == 0
        assert profile["avg_rating"] == 0.0


# ═══════════════════════════════════════════════════════════════════════
#  MediaService (additional coverage for search, show_top_rated, _type_details)
# ═══════════════════════════════════════════════════════════════════════

class TestMediaServiceExtra:

    @patch("services.media_service.CacheService")
    @patch("services.media_service.SessionLocal")
    def test_search_cache_hit(self, mock_sl, mock_cache_cls, capsys):
        mock_cache = MagicMock()
        mock_cache.get.return_value = [[1, "movie", "Test", "Drama", "Dir", 2025, 4.5, "120min"]]
        mock_cache_cls.return_value = mock_cache
        MediaService.search("Test")
        out = capsys.readouterr().out
        assert "Cache" in out or "Test" in out

    @patch("services.media_service.CacheService")
    @patch("services.media_service.SessionLocal")
    def test_search_no_results(self, mock_sl, mock_cache_cls, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache = MagicMock()
        mock_cache.get.return_value = None
        mock_cache_cls.return_value = mock_cache
        mock_db.query.return_value.filter.return_value.all.return_value = []
        MediaService.search("nonexistent")
        assert "No matching" in capsys.readouterr().out

    @patch("services.media_service.CacheService")
    @patch("services.media_service.SessionLocal")
    def test_search_db_results(self, mock_sl, mock_cache_cls, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        mock_cache = MagicMock()
        mock_cache.get.return_value = None
        mock_cache_cls.return_value = mock_cache

        mock_media = MagicMock()
        mock_media.id = 1
        mock_media.type = "movie"
        mock_media.title = "Inception"
        mock_media.genre = "Sci-Fi"
        mock_media.artist_or_director = "Nolan"
        mock_media.release_year = 2010
        mock_media.average_rating = 4.8
        mock_media.duration_minutes = 148
        mock_media.language = "English"
        mock_db.query.return_value.filter.return_value.all.return_value = [mock_media]
        MediaService.search("Inception")
        assert "Inception" in capsys.readouterr().out

    @patch("builtins.input", return_value="99")
    def test_show_top_rated_invalid_choice(self, mock_input, capsys):
        MediaService.show_top_rated(cache=None)
        assert "Invalid choice" in capsys.readouterr().out

    @patch("services.media_service.SessionLocal")
    @patch("builtins.input", return_value="1")
    def test_show_top_rated_from_db(self, mock_input, mock_sl, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db

        mock_media = MagicMock()
        mock_media.id = 1
        mock_media.title = "Top Movie"
        mock_media.average_rating = 4.9

        with patch.object(MediaFactory, "get_top_rated", return_value=[mock_media]):
            MediaService.show_top_rated(cache=None)
        out = capsys.readouterr().out
        assert "Top Movie" in out

    @patch("services.media_service.SessionLocal")
    @patch("builtins.input", return_value="1")
    def test_show_top_rated_no_media(self, mock_input, mock_sl, capsys):
        mock_db = MagicMock()
        mock_sl.return_value = mock_db
        with patch.object(MediaFactory, "get_top_rated", return_value=[]):
            MediaService.show_top_rated(cache=None)
        assert "No top-rated" in capsys.readouterr().out

    @patch("builtins.input", return_value="1")
    def test_show_top_rated_cache_hit(self, mock_input, capsys):
        mock_cache = MagicMock()
        mock_cache.get.return_value = json.dumps([[1, "CachedMovie", 4.9]])
        MediaService.show_top_rated(cache=mock_cache)
        out = capsys.readouterr().out
        assert "CachedMovie" in out

    def test_type_details_movie(self):
        from services.media_service import _type_details
        m = MagicMock(type="movie", duration_minutes=120, language="English",
                      duration_seconds=None, album=None, seasons=None, episodes=None, platform=None)
        result = _type_details(m)
        assert "120min" in result
        assert "English" in result

    def test_type_details_song(self):
        from services.media_service import _type_details
        m = MagicMock(type="song", duration_seconds=300, album="Greatest Hits",
                      duration_minutes=None, language=None, seasons=None, episodes=None, platform=None)
        result = _type_details(m)
        assert "300s" in result
        assert "Greatest Hits" in result

    def test_type_details_webshow(self):
        from services.media_service import _type_details
        m = MagicMock(type="webshow", seasons=3, episodes=24, platform="netflix",
                      duration_minutes=None, language=None, duration_seconds=None, album=None)
        result = _type_details(m)
        assert "3S" in result
        assert "24ep" in result
        assert "netflix" in result

    def test_type_details_unknown_type(self):
        from services.media_service import _type_details
        m = MagicMock(type="podcast", duration_minutes=None, language=None,
                      duration_seconds=None, album=None, seasons=None, episodes=None, platform=None)
        assert _type_details(m) == "—"


# ═══════════════════════════════════════════════════════════════════════
#  media_review.py CLI (main function)
# ═══════════════════════════════════════════════════════════════════════

class TestCLIMain:

    @patch("media_review.CacheService")
    @patch("media_review.AuthService")
    def test_register_command(self, mock_auth, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--register", "alice", "pass123"]):
            main()
        mock_auth.register.assert_called_once_with("alice", "pass123")

    @patch("media_review.CacheService")
    @patch("media_review.AuthService")
    def test_login_command(self, mock_auth, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--login", "alice", "pass123"]):
            main()
        mock_auth.login.assert_called_once_with("alice", "pass123")

    @patch("media_review.CacheService")
    @patch("media_review.AuthService")
    def test_logout_command(self, mock_auth, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--logout"]):
            main()
        mock_auth.logout.assert_called_once()

    @patch("media_review.CacheService")
    @patch("media_review.AuthService")
    def test_whoami_logged_in(self, mock_auth, mock_cache, capsys):
        from media_review import main
        mock_auth.get_current_user.return_value = MagicMock(username="alice")
        with patch("sys.argv", ["prog", "--whoami"]):
            main()
        assert "alice" in capsys.readouterr().out

    @patch("media_review.CacheService")
    @patch("media_review.AuthService")
    def test_whoami_not_logged_in(self, mock_auth, mock_cache, capsys):
        from media_review import main
        mock_auth.get_current_user.return_value = None
        with patch("sys.argv", ["prog", "--whoami"]):
            main()
        assert "No user" in capsys.readouterr().out

    @patch("media_review.CacheService")
    @patch("media_review.MediaService")
    def test_list_command(self, mock_media_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--list"]):
            main()
        mock_media_svc.list_all.assert_called_once()

    @patch("media_review.CacheService")
    @patch("media_review.MediaService")
    def test_search_command(self, mock_media_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--search", "Inception"]):
            main()
        mock_media_svc.search.assert_called_once_with("Inception")

    @patch("media_review.CacheService")
    @patch("media_review.ReviewService")
    def test_review_command(self, mock_review_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--review", "1", "5", "great"]):
            main()
        mock_review_svc.add_review.assert_called_once_with(1, 5, "great")

    @patch("media_review.CacheService")
    @patch("media_review.ReviewService")
    def test_favorite_command(self, mock_review_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--favorite", "42"]):
            main()
        mock_review_svc.add_favorite.assert_called_once_with(42)

    @patch("media_review.CacheService")
    @patch("media_review.ReviewService")
    def test_notifications_command(self, mock_review_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--notifications"]):
            main()
        mock_review_svc.view_notifications.assert_called_once()

    @patch("media_review.CacheService")
    @patch("media_review.ReviewService")
    def test_bulk_review_command(self, mock_review_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--bulk-review", "reviews.csv"]):
            main()
        mock_review_svc.bulk_review.assert_called_once_with("reviews.csv")

    @patch("media_review.CacheService")
    @patch("media_review.RecommendationService")
    def test_recommend_command(self, mock_rec_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--recommend"]):
            main()
        mock_rec_svc.recommend.assert_called_once()

    @patch("media_review.CacheService")
    @patch("media_review.seed_large_data")
    def test_seed_command(self, mock_seed, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--seed"]):
            main()
        mock_seed.assert_called_once()

    @patch("media_review.CacheService")
    @patch("media_review.MediaService")
    def test_top_rated_command(self, mock_media_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--top-rated"]):
            main()
        mock_media_svc.show_top_rated.assert_called_once()

    @patch("media_review.CacheService")
    @patch("media_review.MediaService")
    def test_add_command_movie(self, mock_media_svc, mock_cache):
        from media_review import main
        with patch("sys.argv", ["prog", "--add", "type=movie", "title=Test",
                                 "genre=Drama", "artist_or_director=Dir", "duration_minutes=120"]):
            main()
        mock_media_svc.add_media.assert_called_once_with(
            "movie", title="Test", genre="Drama", artist_or_director="Dir", duration_minutes=120
        )

    @patch("media_review.CacheService")
    def test_add_command_missing_type(self, mock_cache, capsys):
        from media_review import main
        with patch("sys.argv", ["prog", "--add", "title=Test"]):
            main()
        assert "type=movie|song|webshow" in capsys.readouterr().out

    @patch("media_review.CacheService")
    def test_add_command_invalid_field_format(self, mock_cache, capsys):
        from media_review import main
        with patch("sys.argv", ["prog", "--add", "badfield"]):
            main()
        assert "Invalid field format" in capsys.readouterr().out

    @patch("media_review.CacheService")
    def test_add_command_invalid_int_field(self, mock_cache, capsys):
        from media_review import main
        with patch("sys.argv", ["prog", "--add", "type=movie", "title=X", "genre=Drama",
                                 "artist_or_director=D", "duration_minutes=notanumber"]):
            main()
        assert "must be a number" in capsys.readouterr().out

    @patch("media_review.CacheService")
    @patch("media_review.MediaService")
    def test_add_command_validation_error(self, mock_media_svc, mock_cache, capsys):
        from media_review import main
        mock_media_svc.add_media.side_effect = ValueError("duration_minutes must be positive")
        with patch("sys.argv", ["prog", "--add", "type=movie", "title=X", "genre=Drama",
                                 "artist_or_director=D", "duration_minutes=0"]):
            main()
        assert "Validation error" in capsys.readouterr().out

    @patch("media_review.CacheService")
    def test_no_command_provided(self, mock_cache, capsys):
        from media_review import main
        with patch("sys.argv", ["prog"]):
            main()
        assert "No valid command" in capsys.readouterr().out


# ═══════════════════════════════════════════════════════════════════════
#  Session model
# ═══════════════════════════════════════════════════════════════════════

class TestSessionModel:

    def test_create_expiry_default(self):
        before = datetime.utcnow()
        expiry = Session.create_expiry()
        after = datetime.utcnow()
        assert before + timedelta(minutes=30) <= expiry <= after + timedelta(minutes=30)

    def test_create_expiry_custom(self):
        before = datetime.utcnow()
        expiry = Session.create_expiry(minutes=60)
        assert expiry >= before + timedelta(minutes=60)
