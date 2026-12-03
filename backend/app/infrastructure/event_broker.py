"""Hands progress events from the worker thread to the SSE streams (asyncio) safely."""

from __future__ import annotations

import asyncio
import threading
from collections import defaultdict

from app.domain.job import ProgressEvent


class Subscription:
    """One listener of one job's events; `queue` is read inside the event loop."""

    def __init__(self, broker: EventBroker, job_id: str) -> None:
        """Remember the loop the listener lives in."""
        self._broker = broker
        self.job_id = job_id
        self.loop = asyncio.get_running_loop()
        self.queue: asyncio.Queue[ProgressEvent] = asyncio.Queue()

    def close(self) -> None:
        """Stop listening."""
        self._broker.unsubscribe(self)


class EventBroker:
    """Publish from any thread, subscribe from the event loop."""

    def __init__(self) -> None:
        """Start without listeners."""
        self._lock = threading.Lock()
        self._subscriptions: dict[str, list[Subscription]] = defaultdict(list)

    def subscribe(self, job_id: str) -> Subscription:
        """Start listening to `job_id`. Call this from the event loop."""
        subscription = Subscription(self, job_id)
        with self._lock:
            self._subscriptions[job_id].append(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        """Stop delivering to `subscription`."""
        with self._lock:
            listeners = self._subscriptions.get(subscription.job_id, [])
            if subscription in listeners:
                listeners.remove(subscription)

    def publish(self, event: ProgressEvent) -> None:
        """Deliver `event` to every listener of its job (a closed event loop is skipped)."""
        with self._lock:
            listeners = list(self._subscriptions.get(event.job_id, []))
        for subscription in listeners:
            try:
                subscription.loop.call_soon_threadsafe(subscription.queue.put_nowait, event)
            except RuntimeError:
                self.unsubscribe(subscription)
