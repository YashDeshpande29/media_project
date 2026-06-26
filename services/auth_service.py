import os
import logging
import ctypes
from passlib.context import CryptContext
from datetime import datetime
from models import SessionLocal
from models.user import User
from models.session import Session

logger = logging.getLogger(__name__)

pwd_context=CryptContext(schemes=["bcrypt"],deprecated="auto")

class AuthService:
    @staticmethod
    def _get_terminal_pid():
        """Returns the root console process PID — unique per terminal, stable across script runs."""
        kernel32=ctypes.windll.kernel32
        process_list=(ctypes.c_uint * 16)()
        count=kernel32.GetConsoleProcessList(process_list,16)
        if count>0:
            return process_list[count-1]
        return os.getppid()

    @staticmethod
    def hash_password(password):
        return pwd_context.hash(password)
    
    @staticmethod
    def verify_password(plain,hashed):
        return pwd_context.verify(plain,hashed)
    
    @staticmethod
    def register(username,password):
        db=SessionLocal()
        try:
            existing=db.query(User).filter_by(username=username).first()
            if existing:
                logger.warning("Registration failed: username '%s' already exists", username)
                print("Username already exists")
                return
            
            user=User(
                username=username,
                password_hash=AuthService.hash_password(password)
            )
            db.add(user)
            db.commit()
            logger.info("User registered: '%s'", username)
            print("User registered successfully")
        finally:
            db.close()
    
    @staticmethod
    def login(username,password):
        db=SessionLocal()
        try:
            user=db.query(User).filter_by(username=username).first()
            if not user:
                logger.warning("Login failed: user '%s' not found", username)
                print("User not found")
                return  
            if not AuthService.verify_password(password,user.password_hash):
                logger.warning("Login failed: invalid password for '%s'", username)
                print("Invalid password")
                return
            
            terminal_pid=AuthService._get_terminal_pid()
            existing=db.query(Session).filter_by(pid=terminal_pid).first()
            if existing:
                db.delete(existing)
            
            session=Session(
                user_id=user.id,
                pid=terminal_pid,
                expires_at=Session.create_expiry()
            )
            db.add(session)
            db.commit()
            logger.info("User logged in: '%s' (pid=%s)", username, terminal_pid)
            print(f'Logged in as {username}')

            try:
                from services.cache_service import CacheService
                cache = CacheService()
                if cache.enabled:
                    pending = cache.client.llen(f"notifications:{user.id}")
                    if pending > 0:
                        print(f"You have {pending} unread notification(s). Run --notifications to view.")
            except Exception:
                pass
        finally:
            db.close()
    
    @staticmethod
    def get_current_user():
        db=SessionLocal()
        try:
            terminal_pid=AuthService._get_terminal_pid()
            session=db.query(Session).filter_by(pid=terminal_pid).first()
            if not session:
                return None
            if session.expires_at<datetime.utcnow():
                db.delete(session)
                db.commit()
                return None
            return session.user
        finally:
            db.close()
            
    @staticmethod
    def logout():
        db=SessionLocal()
        try:
            terminal_pid=AuthService._get_terminal_pid()
            session=db.query(Session).filter_by(pid=terminal_pid).first()
            if not session:
                print("No active session")
                return
            db.delete(session)
            db.commit()
            logger.info("User logged out (pid=%s)", terminal_pid)
            print("Logged out successfully")
        finally:
            db.close()
