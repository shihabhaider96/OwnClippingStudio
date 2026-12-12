"""The real parts of "Find moments", with stand-ins for the internet and the model server."""

import hashlib
import io
import sys
import urllib.error
import urllib.request
import wave
import zipfile
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pytest

from app.application.job_ports import Cancelled, CancelToken, StepFailedError
from app.application.moment_ports import ModelPaths
from app.domain.moment_prompt import SEARCH_SCHEMA
from app.infrastructure import llama_server
from app.infrastructure.llama_server import (
    LlamaLanguageModel,
    build_request,
    build_server_command,
    sampling,
)
from app.infrastructure.moment_models import (
    LANGUAGE_MODEL,
    RUNTIME,
    SOUND_MODEL,
    MomentModelStore,
    RemoteFile,
)
from app.infrastructure.recordings import SAMPLE_RATE, WavRecordings
from app.infrastructure.whisper_transcriber import ProcessSpeech


def packed(files: Mapping[str, bytes]) -> bytes:
    """A zip archive in memory."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()


BODIES = {
    "llama.zip": packed({"llama-server.exe": b"program", "ggml.dll": b"library"}),
    "model.gguf": b"weights-" * 100,
    "sound.tflite": b"sounds",
}


def remote(name: str, file: str) -> RemoteFile:
    """A small stand-in for a pinned file."""
    body = BODIES[file]
    return RemoteFile(name, file, f"https://x/{file}", len(body), hashlib.sha256(body).hexdigest())


class Answer(io.BytesIO):
    """A download answer with a status."""

    def __init__(self, body: bytes, status: int) -> None:
        """The bytes still to send."""
        super().__init__(body)
        self.status = status


class Web:
    """Serves the stand-in files, honouring requests for the rest of one."""

    def __init__(self) -> None:
        """Nothing was asked for yet."""
        self.bodies = dict(BODIES)
        self.asked: list[tuple[str, str | None]] = []
        self.resumes = True
        self.error: Exception | None = None

    def open(self, request: urllib.request.Request) -> Answer:
        """Answer one request."""
        name = request.full_url.rsplit("/", 1)[1]
        wanted = request.get_header("Range")
        self.asked.append((name, wanted))
        if self.error:
            raise self.error
        if wanted and self.resumes:
            return Answer(self.bodies[name][int(wanted[6:-1]) :], 206)
        return Answer(self.bodies[name], 200)


def store(folder: Path, web: Web, free: int = 10**9) -> MomentModelStore:
    """A model store on stand-in files."""
    files = (
        remote("runtime", "llama.zip"),
        remote("language", "model.gguf"),
        remote("sound", "sound.tflite"),
    )
    return MomentModelStore(lambda: folder, files, web.open, lambda _: free)


def test_everything_is_downloaded_once_and_the_program_unpacked(tmp_path: Path) -> None:
    web = Web()
    models = store(tmp_path, web)
    assert [d.name for d in models.missing()] == ["runtime", "language", "sound"]
    progress: list[float | None] = []
    paths = models.ensure(progress.append, CancelToken())
    assert paths.runtime.read_bytes() == b"program"
    assert paths.language_model.read_bytes() == BODIES["model.gguf"]
    assert progress[-1] == pytest.approx(1.0)
    assert models.missing() == []
    models.ensure(progress.append, CancelToken())
    assert len(web.asked) == 3
    assert not list(tmp_path.rglob("*.zip"))


@pytest.mark.parametrize("resumes", [True, False])
def test_a_stopped_download_continues(tmp_path: Path, resumes: bool) -> None:
    web = Web()
    web.resumes = resumes
    models = store(tmp_path, web)
    unfinished = models.paths().language_model.with_name("model.gguf.download")
    unfinished.parent.mkdir(parents=True)
    unfinished.write_bytes(BODIES["model.gguf"][:300])
    paths = models.ensure(lambda _: None, CancelToken())
    assert paths.language_model.read_bytes() == BODIES["model.gguf"]
    assert ("model.gguf", "bytes=300-") in web.asked
    assert not unfinished.exists()


def test_cancelling_keeps_what_arrived(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.infrastructure.moment_models._CHUNK_BYTES", 16)
    token = CancelToken()
    with pytest.raises(Cancelled):
        store(tmp_path, Web()).ensure(lambda _: token.cancel(), token)
    assert [path.stat().st_size for path in tmp_path.rglob("*.download")] == [16]


def test_a_damaged_download_is_thrown_away(tmp_path: Path) -> None:
    web = Web()
    web.bodies["llama.zip"] = web.bodies["llama.zip"][::-1]
    with pytest.raises(StepFailedError) as failure:
        store(tmp_path, web).ensure(lambda _: None, CancelToken())
    assert failure.value.code == "model_download_failed"
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_downloads_that_cannot_fit_are_not_started(tmp_path: Path) -> None:
    web = Web()
    with pytest.raises(StepFailedError) as failure:
        store(tmp_path, web, free=3).ensure(lambda _: None, CancelToken())
    assert failure.value.code == "disk_full" and web.asked == []


def test_a_missing_connection_is_named(tmp_path: Path) -> None:
    web = Web()
    web.error = urllib.error.URLError(OSError("refused"))
    with pytest.raises(StepFailedError) as failure:
        store(tmp_path, web).ensure(lambda _: None, CancelToken())
    assert failure.value.code == "model_download_failed"


def test_the_pinned_files_are_fixed_releases() -> None:
    for item in (RUNTIME, LANGUAGE_MODEL, SOUND_MODEL):
        assert item.url.startswith("https://") and len(item.sha256) == 64
    assert "/resolve/main/" not in LANGUAGE_MODEL.url
    assert "/releases/download/b" in RUNTIME.url


def test_the_server_listens_only_on_this_pc(tmp_path: Path) -> None:
    paths = ModelPaths(tmp_path / "llama-server.exe", tmp_path / "m.gguf", tmp_path / "s")
    card = build_server_command(paths, 5000, "secret", on_card=True)
    assert card[card.index("--host") + 1] == "127.0.0.1"
    assert card[card.index("--api-key") + 1] == "secret"
    assert card[card.index("-ngl") + 1] == "99"
    processor = build_server_command(paths, 5000, "secret", on_card=False)
    assert processor[processor.index("--device") + 1] == "none"


def test_the_same_question_is_asked_the_same_way_every_time() -> None:
    first = build_request("system", "user", SEARCH_SCHEMA, again=False)
    second = build_request("system", "user", SEARCH_SCHEMA, again=False)
    assert first == second
    assert first["temperature"] == 0.0 and isinstance(first["seed"], int)


def test_search_again_asks_with_another_seed_and_some_freedom() -> None:
    repeatable, seed = sampling(again=False, variation=0)
    varied, other_seed = sampling(again=False, variation=5)
    assert repeatable == 0.0 and varied > 0.0
    assert other_seed != seed
    assert sampling(again=False, variation=5) == (varied, other_seed)


def test_an_unusable_answer_is_asked_again_with_more_freedom_and_the_same_seed() -> None:
    plain, seed = sampling(again=False, variation=0)
    retry, retry_seed = sampling(again=True, variation=0)
    assert retry > plain and retry_seed == seed


def test_the_answer_must_have_the_asked_shape() -> None:
    request = build_request("system", "user", SEARCH_SCHEMA, again=False)
    assert request["response_format"]["json_schema"]["schema"] == SEARCH_SCHEMA
    assert request["chat_template_kwargs"] == {"enable_thinking": False}
    assert build_request("s", "u", {}, again=True)["temperature"] > request["temperature"]


# Stands in for llama-server. Arguments: port, key, and whether the "card" works.
SERVER = """
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port, key, mode = int(sys.argv[1]), sys.argv[2], sys.argv[3]
if mode == "dies":
    sys.exit("no such device")
class Handler(BaseHTTPRequestHandler):
    def send(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        self.send(200, {})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.headers["Authorization"] != "Bearer " + key or mode == "breaks":
            self.send(500, {"error": "lost device"})
        else:
            self.send(200, {"choices": [{"message": {"content": mode}}]})
    def log_message(self, *args):
        pass
HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def stand_in(monkeypatch: pytest.MonkeyPatch, card: str, processor: str) -> list[bool]:
    """Replace llama-server; returns where each start ran."""
    starts: list[bool] = []

    def command(paths: ModelPaths, port: int, key: str, *, on_card: bool) -> list[str]:
        """The stand-in's command line."""
        starts.append(on_card)
        return [sys.executable, "-c", SERVER, str(port), key, card if on_card else processor]

    monkeypatch.setattr(llama_server, "build_server_command", command)
    return starts


def ask(tmp_path: Path, on_card: bool) -> str:
    """Start the stand-in, ask once and close it."""
    paths = ModelPaths(tmp_path / "x", tmp_path / "y", tmp_path / "z")
    model = LlamaLanguageModel(lambda: tmp_path, lambda: on_card)
    token = CancelToken()
    with model.open(paths, token) as session:
        return session.ask("system", "user", {}, token)


@pytest.mark.parametrize(
    ("card", "starts"), [("card", [True]), ("dies", [True, False]), ("breaks", [True, False])]
)
def test_the_processor_takes_over_when_the_card_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, card: str, starts: list[bool]
) -> None:
    ran = stand_in(monkeypatch, card, "processor")
    assert ask(tmp_path, on_card=True) == ("card" if card == "card" else "processor")
    assert ran == starts


def test_a_model_that_never_works_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stand_in(monkeypatch, "dies", "dies")
    with pytest.raises(StepFailedError) as failure:
        ask(tmp_path, on_card=False)
    assert failure.value.code == "model_failed"
    assert "no such device" in failure.value.detail


def write_sound(path: Path, seconds: list[float]) -> None:
    """A 16 kHz mono file with one loudness (0..1) per second."""
    samples = np.concatenate([np.full(SAMPLE_RATE, level * 30_000) for level in seconds])
    with wave.open(str(path), "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(SAMPLE_RATE)
        sound.writeframes(samples.astype("<i2").tobytes())


def test_loudness_is_measured_every_tenth_of_a_second(tmp_path: Path) -> None:
    write_sound(tmp_path / "a.wav", [0.0, 0.5, 0.005])
    levels = WavRecordings().levels(tmp_path / "a.wav", CancelToken())
    assert len(levels) == 30
    assert levels[0] < -100 and levels[15] > -10 and -60 < levels[25] < -30


def test_a_piece_is_cut_out_of_a_recording(tmp_path: Path) -> None:
    write_sound(tmp_path / "a.wav", [0.1, 0.9, 0.2])
    WavRecordings().cut(tmp_path / "a.wav", 1.0, 2.5, tmp_path / "b.wav")
    levels = WavRecordings().levels(tmp_path / "b.wav", CancelToken())
    assert len(levels) == 15 and levels[0] > levels[-1]


def test_a_broken_recording_is_reported(tmp_path: Path) -> None:
    (tmp_path / "a.wav").write_bytes(b"not sound")
    with pytest.raises(StepFailedError) as failure:
        WavRecordings().levels(tmp_path / "a.wav", CancelToken())
    assert failure.value.code == "audio_failed"


def test_an_unusable_sound_model_is_reported(tmp_path: Path) -> None:
    write_sound(tmp_path / "a.wav", [0.1])
    (tmp_path / "model.tflite").write_bytes(b"junk")
    with pytest.raises(StepFailedError) as failure:
        WavRecordings().listen(tmp_path / "a.wav", tmp_path / "model.tflite", CancelToken())
    assert failure.value.code == "model_failed"


# Stands in for the speech process: answers both kinds of request.
SPEECH = """
import json, sys
for line in sys.stdin:
    request = json.loads(line)
    if "detect" in request:
        print('[language] {"ur": 0.6, "hi": 0.3}')
    else:
        print('[word] {"text": "%s", "start": 0.5, "end": 1.0}' % request["language"])
    print("[done]", flush=True)
"""


def test_the_speech_process_guesses_and_takes_a_language(tmp_path: Path) -> None:
    speech = ProcessSpeech([sys.executable, "-c", SPEECH])
    token = CancelToken()
    try:
        assert speech.detect(tmp_path / "a.wav", token) == {"ur": 0.6, "hi": 0.3}
        [word] = speech.transcribe(tmp_path / "a.wav", lambda _: None, token, "ur")
        assert word.text == "ur"
    finally:
        speech.close()


def test_card_failures_move_detection_to_the_processor(tmp_path: Path) -> None:
    speech = ProcessSpeech(
        [sys.executable, "-c", "raise SystemExit('cuda')"],
        [
            sys.executable,
            "-c",
            SPEECH,
        ],
    )
    try:
        assert speech.detect(tmp_path / "a.wav", CancelToken())["ur"] == 0.6
    finally:
        speech.close()
