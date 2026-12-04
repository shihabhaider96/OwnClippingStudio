"""The single worker thread: one job at a time, in the order they were started."""

from __future__ import annotations

import logging
import queue
import threading

from app.application.heavy_work import HeavySlot
from app.application.job_ports import CancelToken
from app.application.job_runner import JobRunner

logger = logging.getLogger(__name__)

_STOP = object()


class JobWorker:
    """Runs queued jobs one by one on a background thread.

    Heavy work never runs inside a request handler: the API only puts a job id on the queue.
    """

    def __init__(self, runner: JobRunner, slot: HeavySlot | None = None) -> None:
        """Keep the runner and the slot shared with previews; the thread starts with `start()`."""
        self._runner = runner
        self._slot = slot or HeavySlot()
        self._queue: queue.Queue[object] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        # Held while a request checks that no job is active and creates or re-queues one, so two
        # browser tabs pressing a button together cannot both pass the check.
        self.admission = threading.Lock()
        self._current: tuple[str, CancelToken] | None = None
        self._stopping = False

    def start(self) -> None:
        """Start the worker thread (once)."""
        if self._thread is not None:
            return
        with self._lock:
            self._stopping = False
        self._thread = threading.Thread(target=self._loop, name="job-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Interrupt the running job and stop the thread.

        This is not a cancel: the running job and the waiting ones stay unfinished in the database
        and resume at the next start.
        """
        with self._lock:
            self._stopping = True
            if self._current is not None:
                self._current[1].interrupt()
        self._queue.put(_STOP)
        if self._thread is not None:
            self._thread.join(timeout=10)
            self._thread = None

    def enqueue(self, job_id: str) -> None:
        """Run `job_id` after the jobs that are already waiting."""
        self._queue.put(job_id)

    def cancel(self, job_id: str) -> bool:
        """Cancel the job if it is the one running; returns whether it was."""
        with self._lock:
            if self._current is not None and self._current[0] == job_id:
                self._current[1].cancel()
                return True
        return False

    def is_busy(self) -> bool:
        """True while a job is running."""
        with self._lock:
            return self._current is not None

    def wait_until_idle(self, timeout: float) -> bool:
        """Block until the queue is empty and nothing runs (used by tests); False on timeout."""
        done = threading.Event()

        def check() -> None:
            """Signal once every queued job was handled."""
            self._queue.join()
            done.set()

        threading.Thread(target=check, daemon=True).start()
        return done.wait(timeout)

    def _loop(self) -> None:
        """Take job ids from the queue until told to stop."""
        while True:
            item = self._queue.get()
            try:
                if item is _STOP:
                    return
                assert isinstance(item, str)
                token = CancelToken()
                with self._lock:
                    if self._stopping:
                        continue
                    self._current = (item, token)
                try:
                    # A cancelled wait still runs the job, which then records the cancellation.
                    with self._slot.hold(token):
                        if not token.interrupted:
                            self._runner.run(item, token)
                except Exception:
                    logger.exception("Job %s crashed outside the runner", item)
                finally:
                    with self._lock:
                        self._current = None
            finally:
                self._queue.task_done()
