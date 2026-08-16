from __future__ import annotations

from collections import defaultdict
import json
from queue import SimpleQueue
from threading import Lock, Thread
from typing import Any

from application.config import Settings


class RealtimeBroker:
    def publish(self, user_id: str, event: dict[str, Any]) -> int:
        raise NotImplementedError

    def subscribe(self, user_id: str) -> SimpleQueue:
        raise NotImplementedError

    def unsubscribe(self, user_id: str, queue: SimpleQueue) -> None:
        raise NotImplementedError

    def subscriber_count(self, user_id: str) -> int:
        raise NotImplementedError

    def close(self) -> None:
        return None


class InMemoryRealtimeBroker(RealtimeBroker):
    def __init__(self) -> None:
        self._subscribers: dict[str, list[SimpleQueue]] = defaultdict(list)
        self._lock = Lock()

    def publish(self, user_id: str, event: dict[str, Any]) -> int:
        with self._lock:
            queues = list(self._subscribers.get(user_id, []))
        for queue in queues:
            queue.put(event)
        return len(queues)

    def subscribe(self, user_id: str) -> SimpleQueue:
        queue: SimpleQueue = SimpleQueue()
        with self._lock:
            self._subscribers[user_id].append(queue)
        return queue

    def unsubscribe(self, user_id: str, queue: SimpleQueue) -> None:
        with self._lock:
            buckets = self._subscribers.get(user_id, [])
            if queue in buckets:
                buckets.remove(queue)
            if not buckets:
                self._subscribers.pop(user_id, None)

    def subscriber_count(self, user_id: str) -> int:
        with self._lock:
            return len(self._subscribers.get(user_id, []))


class RedisRealtimeBroker(RealtimeBroker):
    def __init__(self, redis_url: str, local: InMemoryRealtimeBroker) -> None:
        import redis

        self._local = local
        self._redis = redis.Redis.from_url(redis_url, decode_responses=True)
        self._pubsub = self._redis.pubsub()
        self._pubsub.psubscribe("chat.user.*")
        self._closed = False
        self._thread = Thread(target=self._listen, name="messaging-redis-pubsub", daemon=True)
        self._thread.start()

    def publish(self, user_id: str, event: dict[str, Any]) -> int:
        payload = json.dumps({"user_id": user_id, "event": event}, ensure_ascii=False)
        self._redis.publish(f"chat.user.{user_id}", payload)
        return self._local.subscriber_count(user_id)

    def subscribe(self, user_id: str) -> SimpleQueue:
        return self._local.subscribe(user_id)

    def unsubscribe(self, user_id: str, queue: SimpleQueue) -> None:
        self._local.unsubscribe(user_id, queue)

    def subscriber_count(self, user_id: str) -> int:
        return self._local.subscriber_count(user_id)

    def close(self) -> None:
        self._closed = True
        try:
            self._pubsub.close()
        finally:
            self._redis.close()

    def _listen(self) -> None:
        for item in self._pubsub.listen():
            if self._closed:
                return
            if item.get("type") not in {"message", "pmessage"}:
                continue
            raw = item.get("data")
            if not isinstance(raw, str):
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                continue
            user_id = payload.get("user_id")
            event = payload.get("event")
            if isinstance(user_id, str) and isinstance(event, dict):
                self._local.publish(user_id, event)


def build_realtime_broker(settings: Settings) -> RealtimeBroker:
    local = InMemoryRealtimeBroker()
    redis_url = (settings.redis_url or "").strip()
    if not redis_url:
        return local
    try:
        return RedisRealtimeBroker(redis_url, local)
    except Exception:
        return local
