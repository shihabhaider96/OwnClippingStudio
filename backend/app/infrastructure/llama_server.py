"""Runs the local language model with llama.cpp's server.

The server runs as a child of the app, below normal priority, listens only on 127.0.0.1 on a free
port and wants a key that only this process knows. It is started for one search and ended after
it, which gives the memory of the model back. It uses the graphics card when asked; if it cannot
start there or stops answering, the processor takes over.
"""

from __future__ import annotations

import json
import logging
import secrets
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.application.job_ports import CancelToken, StepFailedError
from app.application.moment_ports import ModelPaths
from app.infrastructure.process import creation_flags, kill_tree, media_threads

logger = logging.getLogger(__name__)

_HOST = "127.0.0.1"
CONTEXT_TOKENS = 8192
_ANSWER_TOKENS = 1200
# The same transcript must give the same moments: no randomness and one fixed seed. "Search again"
# asks for another variation on purpose, which adds a little randomness with a seed of its own.
_FIXED_SEED = 20_241_204
_TEMPERATURE = 0.0
_VARIATION_TEMPERATURE = 0.4
_SECOND_TRY_TEMPERATURE = 0.6
# Loading 2.6 GB from a slow disk can take a while.
_START_TIMEOUT_SECONDS = 180
# One answer on the processor takes minutes; far longer means it is stuck.
_ANSWER_TIMEOUT_SECONDS = 900
_POLL_SECONDS = 0.5
_LOG_NAME = "llama-server.log"
_TAIL_CHARS = 2000
# Talking to 127.0.0.1 must never go through a proxy.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def build_server_command(paths: ModelPaths, port: int, key: str, *, on_card: bool) -> list[str]:
    """The command line of the model server."""
    device = ["-ngl", "99"] if on_card else ["--device", "none", "-ngl", "0"]
    return [
        str(paths.runtime),
        *["-m", str(paths.language_model), "--host", _HOST, "--port", str(port)],
        *["--api-key", key, "--no-webui", "--offline"],
        *["-c", str(CONTEXT_TOKENS), "-np", "1", "-t", str(media_threads())],
        *["--cache-ram", "0"],
        *device,
    ]


def sampling(*, again: bool, variation: int) -> tuple[float, int]:
    """The temperature and the seed of one question.

    Variation 0 is the repeatable search. A higher one (Search again) uses another seed and some
    freedom. An unusable first answer is asked once more with more freedom and the same seed.
    """
    seed = _FIXED_SEED + variation
    if again:
        return _SECOND_TRY_TEMPERATURE, seed
    return (_VARIATION_TEMPERATURE if variation else _TEMPERATURE), seed


def build_request(
    system: str, user: str, schema: Mapping[str, Any], *, again: bool, variation: int = 0
) -> dict[str, Any]:
    """The question as the server's chat endpoint wants it; the answer's shape is enforced."""
    temperature, seed = sampling(again=again, variation=variation)
    return {
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "seed": seed,
        "max_tokens": _ANSWER_TOKENS,
        # Answer directly instead of "thinking" first, which takes many times longer.
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": dict(schema)},
        },
    }


def _free_port() -> int:
    """A port nobody listens on right now."""
    with socket.socket() as probe:
        probe.bind((_HOST, 0))
        return int(probe.getsockname()[1])


class LlamaSession:
    """One running model server."""

    def __init__(
        self,
        paths: ModelPaths,
        scratch: Path,
        cancel: CancelToken,
        *,
        on_card: bool,
        variation: int = 0,
    ) -> None:
        """Remember how to start; the server starts with `start`."""
        self._variation = variation
        self._paths = paths
        self._scratch = scratch
        self._cancel = cancel
        self.on_card = on_card
        self._process: subprocess.Popen[str] | None = None
        self._base = ""
        self._key = ""
        self._forget: Callable[[], None] = lambda: None

    def start(self) -> None:
        """Start the server and wait until the model is loaded.

        Raises:
            StepFailedError: `model_failed`.
            Cancelled: when stopped.
        """
        try:
            self._launch()
        except StepFailedError:
            if not self.on_card:
                raise
            logger.warning("The language model did not start on the graphics card")
            self.on_card = False
            self._launch()

    def ask(
        self,
        system: str,
        user: str,
        schema: Mapping[str, Any],
        cancel: CancelToken,
        *,
        again: bool = False,
    ) -> str:
        """The model's answer.

        Raises:
            StepFailedError: `model_failed`.
            Cancelled: when stopped.
        """
        request = build_request(system, user, schema, again=again, variation=self._variation)
        try:
            return self._post(request, cancel)
        except StepFailedError:
            if not self.on_card:
                raise
            logger.warning("The language model failed on the graphics card; using the processor")
            self.close()
            self.on_card = False
            self._launch()
            return self._post(request, cancel)

    def close(self) -> None:
        """End the server."""
        self._forget()
        process, self._process = self._process, None
        if process is not None:
            kill_tree(process)
            process.wait()

    def _launch(self) -> None:
        """Start a server process and wait for it to be ready."""
        self.close()
        self._cancel.raise_if_cancelled()
        self._scratch.mkdir(parents=True, exist_ok=True)
        port, self._key = _free_port(), secrets.token_hex(16)
        self._base = f"http://{_HOST}:{port}"
        command = build_server_command(self._paths, port, self._key, on_card=self.on_card)
        log = self._scratch / _LOG_NAME
        try:
            with log.open("w", encoding="utf-8") as output:
                self._process = subprocess.Popen(
                    command,
                    cwd=self._scratch,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    text=True,
                    creationflags=creation_flags(),
                )
        except OSError as error:
            raise StepFailedError("model_failed", str(error)) from error
        process = self._process
        self._forget = self._cancel.on_cancel(lambda: kill_tree(process))
        deadline = time.monotonic() + _START_TIMEOUT_SECONDS
        while time.monotonic() < deadline and process.poll() is None:
            try:
                with _OPENER.open(f"{self._base}/health", timeout=2) as response:
                    if response.status == 200:
                        return
            except OSError:
                # Not listening yet, or still loading (it answers 503 until then).
                pass
            time.sleep(_POLL_SECONDS)
        self._cancel.raise_if_cancelled()
        tail = _tail(log)
        logger.warning("llama-server did not start: %s", tail)
        self.close()
        raise StepFailedError("model_failed", tail)

    def _post(self, body: Mapping[str, Any], cancel: CancelToken) -> str:
        """Send one question. Cancelling ends the server, which ends the wait."""
        cancel.raise_if_cancelled()
        request = urllib.request.Request(
            f"{self._base}/v1/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
        )
        try:
            with _OPENER.open(request, timeout=_ANSWER_TIMEOUT_SECONDS) as response:
                content = json.load(response)["choices"][0]["message"]["content"]
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            cancel.raise_if_cancelled()
            detail = (
                error.read().decode("utf-8", "replace")
                if isinstance(error, urllib.error.HTTPError)
                else str(error)
            )
            logger.warning("The language model did not answer: %.500s", detail)
            raise StepFailedError("model_failed", detail[:_TAIL_CHARS]) from error
        return content if isinstance(content, str) else ""


def _tail(log: Path) -> str:
    """The end of the server's log."""
    try:
        return log.read_text(encoding="utf-8", errors="replace")[-_TAIL_CHARS:]
    except OSError:
        return ""


class LlamaLanguageModel:
    """The real `LanguageModel`."""

    def __init__(self, scratch_dir: Callable[[], Path], use_card: Callable[[], bool]) -> None:
        """`use_card` is asked at every start, because free card memory changes."""
        self._scratch_dir = scratch_dir
        self._use_card = use_card

    @contextmanager
    def open(
        self, paths: ModelPaths, cancel: CancelToken, variation: int = 0
    ) -> Iterator[LlamaSession]:
        """A loaded model for one search; `variation` 0 is the repeatable one."""
        session = LlamaSession(
            paths,
            self._scratch_dir() / "moments",
            cancel,
            on_card=self._use_card(),
            variation=variation,
        )
        try:
            session.start()
            yield session
        finally:
            session.close()
