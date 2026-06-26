# Media Review System

A CLI-based media review platform for **Movies**, **Songs**, and **Web Shows**. Users can register, log in, review media, manage favorites, and get personalized recommendations — all from the terminal.

---

## Tech Stack

| Layer            | Technology                           |
| ---------------- | -------------------------------------|
| Language         | Python 3.7+                          |
| Database         | SQLite (`media_review.db`)           |
| ORM              | SQLAlchemy (single-table inheritance)|
| Caching          | Redis (optional, graceful fallback)  |
| Authentication   | Passlib (bcrypt hashing)             |
| Testing          | pytest                               |
| Data Generation  | Faker                                |
| CLI Formatting   | tabulate                             |

---

## Project Structure

```
media_project/
├── media_review.py                # Main CLI entry point
├── seed_large_data.py             # Database seeding script
├── requirements.txt               # Python dependencies
├── pytest.ini                     # Pytest configuration
├── reviews.csv                    # Sample CSV for bulk reviews
│
├── models/                        # Database models (SQLAlchemy ORM)
│   ├── base.py                    #   Engine & session setup
│   ├── user.py                    #   User model
│   ├── media.py                   #   Media, Movie, Song, WebShow
│   ├── review.py                  #   Review model
│   ├── favorite.py                #   Favorite model
│   └── session.py                 #   Terminal-based session model
│
├── services/                      # Business logic layer
│   ├── auth_service.py            #   Registration, login, sessions
│   ├── media_service.py           #   Media CRUD & search
│   ├── review_service.py          #   Reviews, favorites, bulk ops
│   ├── recommendation_service.py  #   Personalized recommendations
│   └── cache_service.py           #   Redis caching wrapper
│
├── patterns/                      # Design pattern implementations
│   ├── factory.py                 #   Factory pattern for media creation
│   └── observer.py                #   Observer pattern for notifications
│
└── tests/                         # Test suite
    └── test_factory.py            #   Factory pattern unit tests
```

---

## Application Flow

```
User (CLI)
  │
  ▼
media_review.py  ──→  argparse routes commands
  │
  ├──→ AuthService        ──→  User registration / login / session management
  ├──→ MediaService       ──→  Add / list / search media
  ├──→ ReviewService      ──→  Add reviews / favorites / bulk review
  ├──→ RecommendService   ──→  Personalized recommendations
  │
  ├──→ Factory Pattern    ──→  Creates Movie / Song / WebShow objects
  ├──→ Observer Pattern   ──→  Notifies users on favorite media reviews
  │
  ├──→ CacheService       ──→  Redis caching layer (optional)
  └──→ SQLite DB          ──→  Persistent storage via SQLAlchemy ORM
```

---

## Getting Started
 
### 1. Clone the repository

```bash
git clone <repo-url>
cd media_project
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```
```bash
Direct setup command 
setup.bat
```

### 3. (Optional) Start Redis

Redis enables caching and real-time notifications. The app works without it.

```bash
# Linux / Mac
redis-server

# Windows — use WSL or download Redis for Windows
```

### 4. Seed the database

The SQLite database is auto-created on first run. Populate it with sample data:

```bash
python media_review.py --seed
```

This generates 1,000 users, 1,000 media items, 10,000 reviews, and 3,000 favorites.

---

## Features & Commands

### Authentication

Terminal-based sessions using Windows console PID. Sessions expire after 30 minutes.

| Action     | Command                                          |
| ---------- | ------------------------------------------------ |
| Register   | `python media_review.py --register <user> <pass>`|
| Login      | `python media_review.py --login <user> <pass>`   |
| Logout     | `python media_review.py --logout`                |
| Who am I   | `python media_review.py --whoami`                |

### Media Management

Supports three media types: **movie**, **song**, **webshow** — created via the Factory pattern with type-specific validation.

| Action | Command |
| ------ | ------- |
| List media (interactive) | `python media_review.py --list` |
| Search by title | `python media_review.py --search "Inception"` |

**Add a movie:**

```bash
python media_review.py --add type=movie title="Inception" genre=Sci-Fi artist_or_director=Nolan duration_minutes=148 language=English
```

**Add a song:**

```bash
python media_review.py --add type=song title="Bohemian Rhapsody" genre=Rock artist_or_director=Queen duration_seconds=355 album="A Night at the Opera"
```

**Add a web show:**

```bash
python media_review.py --add type=webshow title="Stranger Things" genre=Sci-Fi artist_or_director="Duffer Brothers" seasons=4 episodes=34 platform=netflix
```

### Reviews & Favorites

| Action             | Command                                                             |
| -------------------|----------------------------------------------------------------------
| Add review         | `python media_review.py --review <media_id> <rating 1-5> "comment"` |
| Add favorite       | `python media_review.py --favorite <media_id>`                      |
| Bulk review (CSV)  | `python media_review.py --bulk-review reviews.csv`                  |
| View notifications | `python media_review.py --notifications`                            |

### Top Rated Media


```bash
python media_review.py --top-rated
```


### Recommendations

```bash
python media_review.py --recommend
```

The recommendation engine scores media using a weighted algorithm:

- **Genre preference** — 35%
- **Artist preference** — 25%
- **Average rating** — 20%
- **Genre boost** — applied when user's avg rating for a genre is >= 4.0
- **Favorite bonus** — from favorited items

Already reviewed or favorited items are excluded. Falls back to top-rated media for new users.

### Database Seeding

```bash
python media_review.py --seed
# or standalone:
python seed_large_data.py
```

---

## Design Patterns

### Factory Pattern (`patterns/factory.py`)

Used for creating media objects with type-specific validation and defaults.

- **Abstract base:** `MediaCreator`
- **Concrete creators:** `MovieCreator`, `SongCreator`, `WebShowCreator`
- **Registry factory:** `MediaFactory` — extensible via `register()` for new media types
- **Query helpers:** `show_top_rated()`, `get_genres()`, 

### Observer Pattern (`patterns/observer.py`)

Notifies users when media they favorited receives a new review.

- **Subject:** `ReviewSubject`
- **Notification store:** Redis lists (`notifications:{user_id}`)
- **Bulk support:** Redis pipelines for efficient multi-user notifications

---

## Database Schema

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│  users   │     │  media   │     │ sessions │
├──────────┤     ├──────────┤     ├──────────┤
│ id (PK)  │◄──┐ │ id (PK)  │     │ id (PK)  │
│ username │   │ │ title    │     │ user_id  │──► users
│ password │   │ │ genre    │     │ pid      │
│ created  │   │ │ artist   │     │ created  │
└──────────┘   │ │ year     │     │ expires  │
               │ │ rating   │     └──────────┘
               │ │ type     │
               │ │ (movie/  │
               │ │  song/   │
               │ │  webshow)│
               │ └──────────┘
               │       ▲
               │       │
        ┌──────┴───┐  ┌┴─────────┐
        │ reviews  │  │favorites │
        ├──────────┤  ├──────────┤
        │ id (PK)  │  │ id (PK)  │
        │ user_id  │  │ user_id  │──► users
        │ media_id │  │ media_id │──► media
        │ rating   │  └──────────┘
        │ comment  │
        │ created  │
        └──────────┘
```

Media uses **single-table inheritance** — Movie, Song, and WebShow share the `media` table with a `type` discriminator column and type-specific nullable fields.

---

## Running Tests

```bash
# Run all tests
pytest

# Verbose output
pytest -v

# Specific test file
pytest tests/test_factory.py
```

---

## Caching Strategy (Redis)

| Cache Key                    | Description              | TTL     |
| ---------------------------- | ------------------------ | ------- |
| `media:list:{type}`          | Media listing by type    | 5 min   |
| `media:search:{title}`       | Search results           | 5 min   |
| `recommend:{user_id}:{type}` | Recommendations          | 5 min   |

Cache is automatically invalidated when reviews or favorites are added.

---

## Logging

All operations are logged to `app.log` in the project root (DEBUG level). Warnings and errors also print to the console. The log file is git-ignored.

Key events logged: authentication attempts, media creation, reviews, bulk operations, cache hits/misses, and recommendation generation.

---

## Key Implementation Highlights

- **Terminal-based auth** — uses Windows console PID (`kernel32.GetConsoleProcessList`) so each terminal maintains its own session
- **Polymorphic ORM** — SQLAlchemy single-table inheritance for Movies, Songs, and Web Shows
- **Multi-threaded bulk import** — `ThreadPoolExecutor` with 5 workers for CSV review imports
- **Graceful Redis fallback** — all features work without Redis; caching and notifications are simply skipped
- **Weighted recommendation engine** — combines genre affinity, artist preference, and rating history
- **Extensible factory** — register new media types without modifying existing code
