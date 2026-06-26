from sqlalchemy import Column, Integer, String, Float
from sqlalchemy.orm import relationship
from .base import Base


class Media(Base):
    __tablename__ = "media"
    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    genre = Column(String)
    artist_or_director = Column(String)
    release_year = Column(Integer)
    listen_count = Column(Integer, default=0)
    average_rating = Column(Float, default=0.0)
    type = Column(String)

    # Movie-specific
    duration_minutes = Column(Integer, nullable=True)
    language = Column(String, nullable=True)

    # Song-specific
    album = Column(String, nullable=True)
    duration_seconds = Column(Integer, nullable=True)

    # WebShow-specific
    seasons = Column(Integer, nullable=True)
    episodes = Column(Integer, nullable=True)
    platform = Column(String, nullable=True)

    reviews = relationship("Review", back_populates="media")
    favorites = relationship("Favorite", back_populates="media")

    __mapper_args__ = {
        'polymorphic_identity': 'media',
        'polymorphic_on': 'type'
    }


class Movie(Media):
    __mapper_args__ = {'polymorphic_identity': 'movie'}


class WebShow(Media):
    __mapper_args__ = {'polymorphic_identity': 'webshow'}


class Song(Media):
    __mapper_args__ = {'polymorphic_identity': 'song'}
