import logging
import redis
import json

logger = logging.getLogger(__name__)


class CacheService:

    def __init__(self):
        try:
            self.client = redis.Redis(
                host="localhost",
                port=6379,
                decode_responses=True
            )
            self.client.ping()
            self.enabled = True
        except Exception:
            self.enabled = False

    def get(self, key):
        if not self.enabled:
            return None
        try:
            data = self.client.get(key)
            if data:
                print(f"[Redis] Fetched from cache -> {key}")
                return json.loads(data)
            return None
        except Exception:
            return None

    def set(self, key, value, ttl=300):
        if not self.enabled:
            return
        try:
            self.client.setex(key, ttl, json.dumps(value))
        except Exception:
            pass

    def delete(self, key):
        if not self.enabled:
            return
        try:
            self.client.delete(key)
        except Exception:
            pass

    def delete_pattern(self, pattern):
        if not self.enabled:
            return
        try:
            keys = list(self.client.scan_iter(pattern))
            if keys:
                self.client.delete(*keys)
        except Exception:
            pass