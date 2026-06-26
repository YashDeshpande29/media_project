from sqlalchemy import Column,Integer,String,DateTime
from sqlalchemy.orm import relationship
from .base import Base
from datetime import datetime

class User(Base):
    __tablename__="users"
    id=Column(Integer,primary_key=True,)
    username=Column(String,unique=True,index=True)
    password_hash=Column(String)
    created_at=Column(DateTime,default=datetime.utcnow)
    reviews=relationship("Review",back_populates="user")
    sessions=relationship("Session",back_populates="user")
    favorites=relationship("Favorite",back_populates="user")