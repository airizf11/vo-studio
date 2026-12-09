"""Core studio: voice library on disk + synthesis orchestration. Model-agnostic."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import tempfile
import threading
import time
import zipfile
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Protocol

from . import audio, captions
from .captions import MixResult, Segment
from .script import Line, parse_script
from .textutil import slugify

AUDIO_EXT = ("wav", "m4a", "mp3", "aac", "flac", "ogg")
FALLBACK_EXPRESSIONS = ("netral", "hangat", "datar")


class Synthesizer(Protocol):
    def __call__(self, text: str, reference_wav: Path, transcript: str, steps: int, out_wav: Path) -> None:
        """Generate `text` in the voice/style of `reference_wav` and write a WAV to `out_wav`."""

    def design(self, description: str, text: str, steps: int, out_wav: Path) -> None:
        """Optional: generate `text` in a brand-new voice described by `description` (no reference)."""


@dataclass(frozen=True)
class Reference:
    wav: Path         # cached mono 48 kHz copy
    transcript: str
    source: Path      # original file inside the data dir


@dataclass
class Library:
    voices: dict[str, dict[str, Reference]] = field(default_factory=dict)
    missing_transcript: list[str] = field(default_factory=list)   # audio without .txt
    pending: list[str] = field(default_factory=list)              # .txt without audio (not recorded yet)


class LazySynthesizer:
    """Wraps a synthesizer factory: the model loads in the background (`start_background`) or on first use.

    While loading, `state` is "loading"; generation calls simply wait for the load to finish."""

    def __init__(self, factory: Callable[[], Synthesizer], supports_design: bool = True):
        self._factory = factory
        self._synth: Synthesizer | None = None
        self._lock = threading.Lock()
        self.state = "idle"            # idle | loading | ready | error
        self.error = ""
        self.load_started = 0.0
        self.log: Callable[[str], None] = print
        if not supports_design:
            self.design = None

    def load(self) -> Synthesizer:
        with self._lock:
            if self._synth is None:
                self.state, self.error, self.load_started = "loading", "", time.monotonic()
                self.log("⏳ Memuat model (sekali saja)…")
                try:
                    self._synth = self._factory()
                except Exception as e:
                    self.state, self.error = "error", f"{type(e).__name__}: {e}"
                    self.log(f"❌ Model gagal dimuat: {self.error}")
                    raise
                self.state = "ready"
                self.log(f"✅ Model siap ({_fmt_secs(time.monotonic() - self.load_started)})")
            return self._synth

    def start_background(self) -> None:
        def run():
            try:
                self.load()
            except Exception:
                pass            # state/error are shown in the UI; the next Generate retries
        threading.Thread(target=run, name="model-warmup", daemon=True).start()

    def __call__(self, *args, **kwargs):
        return self.load()(*args, **kwargs)

    def design(self, *args, **kwargs):
        return self.load().design(*args, **kwargs)


class Stopped(Exception):
    """Raised inside a job when the user pressed Stop."""


@dataclass
class JobStatus:
    name: str
    total: int
    done: int = 0
    detail: str = ""
    started: float = field(default_factory=time.monotonic)
    take_secs: list[float] = field(default_factory=list)

    def take_done(self, secs: float) -> None:
        self.done += 1
        self.take_secs.append(secs)

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def eta(self) -> float | None:
        if not self.take_secs:
            return None
        return sum(self.take_secs) / len(self.take_secs) * max(self.total - self.done, 0)


@dataclass
class ScriptResult:
    run_dir: Path
    files: list[Path]
    log: list[str]
    archive: Path
    mix: MixResult | None = None


def default_cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return Path(base) / "vo-studio"


def scan_library(voices_dir: Path, cache_dir: Path) -> Library:
    lib = Library()
    if not voices_dir.is_dir():
        return lib
    for vdir in sorted(p for p in voices_dir.iterdir() if p.is_dir()):
        voice = slugify(vdir.name)
        refs: dict[str, Reference] = {}
        for path in sorted(vdir.iterdir()):
            ext = path.suffix.lower().lstrip(".")
            if ext == "txt":
                if not any(path.with_suffix(f".{e}").exists() for e in AUDIO_EXT):
                    lib.pending.append(f"{voice}/{path.stem}")
                continue
            if ext not in AUDIO_EXT:
                continue
            txt = path.with_suffix(".txt")
            if not txt.exists():
                lib.missing_transcript.append(f"{voice}/{path.name}")
                continue
            cached = cache_dir / f"{voice}__{path.stem}.wav"
            if not cached.exists() or cached.stat().st_mtime < path.stat().st_mtime:
                audio.to_reference_wav(path, cached)
            refs[slugify(path.stem)] = Reference(cached, txt.read_text(encoding="utf-8").strip(), path)
        if refs:
            lib.voices[voice] = refs
    return lib


class Studio:
    def __init__(self, data_dir: str | Path, synthesizer: Synthesizer | None = None,
                 cache_dir: str | Path | None = None, default_voice: str | None = None, aligner=None):
        audio.require_ffmpeg()
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.voices_dir = self.data_dir / "voices"
        self.output_dir = self.data_dir / "output"
        self.cache_dir = Path(cache_dir) if cache_dir else default_cache_dir()
        for d in (self.voices_dir, self.output_dir, self.cache_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.synthesizer = synthesizer
        self.default_voice = default_voice
        self.library = Library()
        self.job: JobStatus | None = None
        self.log_lines: deque[str] = deque(maxlen=200)
        self._stop = threading.Event()
        self._aligner = aligner              # word aligner; created on first use if None
        if isinstance(synthesizer, LazySynthesizer):
            synthesizer.log = self.log
        self.refresh()

    # ---- library -------------------------------------------------------------------------
    def refresh(self) -> Library:
        self.library = scan_library(self.voices_dir, self.cache_dir)
        return self.library

    def voice_names(self) -> list[str]:
        return sorted(self.library.voices, key=lambda n: (n != self.default_voice, n))

    def expressions(self, voice: str | None) -> list[str]:
        return list(self.library.voices.get(voice or "", {}))

    def resolve_expression(self, voice: str, expression: str | None) -> tuple[str, str]:
        """Return (expression_to_use, warning). Falls back to netral/hangat/datar/first available."""
        available = self.library.voices[voice]
        if expression and expression in available:
            return expression, ""
        for candidate in (*FALLBACK_EXPRESSIONS, *available):
            if candidate in available:
                warning = f'{voice} tidak punya "{expression}" → pakai "{candidate}"' if expression else ""
                return candidate, warning
        raise KeyError(voice)

    def add_reference(self, voice: str, expression: str, audio_file: str | Path, transcript: str) -> Path:
        voice, expression = slugify(voice), slugify(expression)
        if not voice or not expression or not transcript.strip():
            raise ValueError("voice, expression and transcript are required")
        vdir = self.voices_dir / voice
        audio.to_mono_wav(Path(audio_file), vdir / f"{expression}.wav")
        (vdir / f"{expression}.txt").write_text(transcript.strip(), encoding="utf-8")
        return vdir

    # ---- jobs, progress, stop -------------------------------------------------------------
    def log(self, message: str) -> None:
        line = f"[{dt.datetime.now():%H:%M:%S}] {message}"
        self.log_lines.append(line)
        print(line, flush=True)

    def request_stop(self) -> None:
        """Ask the running job to stop after the take currently being generated."""
        if self.job:
            self._stop.set()
            self.log("⏹ Stop diminta, berhenti setelah take yang sedang jalan.")

    def _check_stop(self) -> None:
        if self._stop.is_set():
            raise Stopped()

    @contextmanager
    def _job(self, name: str, total_takes: int):
        self._stop.clear()
        self.job = JobStatus(name, int(total_takes))
        self.log(f"▶ {name}" + (f" ({total_takes} take)" if total_takes else ""))
        try:
            yield self.job
            self.log(f"✅ {name} selesai dalam {_fmt_secs(self.job.elapsed())}")
        except Stopped:
            self.log(f"⏹ {name} dihentikan ({self.job.done}/{self.job.total} take jadi)")
            raise
        except GeneratorExit:
            self.log(f"⏹ {name} dibatalkan")
            raise
        finally:
            self.job = None
            self._stop.clear()

    def model_status(self) -> str:
        s = self.synthesizer
        state = getattr(s, "state", "ready")
        if state == "loading":
            return f"⏳ **Memuat model…** {_fmt_secs(time.monotonic() - s.load_started)} (sekali saja, ±1–2 menit)"
        if state == "idle":
            return "⚪ **Model belum dimuat**, otomatis dimuat saat Generate pertama"
        if state == "error":
            return f"❌ **Model gagal dimuat:** {s.error} · klik Generate untuk coba lagi"
        return ""

    def status_text(self) -> str:
        job = self.job
        if job is None:
            return self.model_status() or "🟢 **Siap**"
        eta = f" · sisa ±{_fmt_secs(job.eta())}" if job.eta() is not None else ""
        stopping = " · ⏳ menghentikan…" if self._stop.is_set() else ""
        takes = f" · take {job.done}/{job.total}" if job.total else ""
        return (f"🔴 **Sibuk:** {job.name}{takes} · {_fmt_secs(job.elapsed())} berjalan"
                f"{eta}{stopping}\n\n{job.detail}")

    # ---- synthesis -----------------------------------------------------------------------
    def _today(self) -> Path:
        return self.output_dir / dt.date.today().isoformat()

    def _iter_render(self, generate: Callable[[Path], None], takes: int, out_dir: Path, stem: str,
                     detail: str) -> Iterator[Path]:
        """Run `generate(raw_wav)` once per take; yield each post-processed `out_dir/<stem>_v<n>.wav`."""
        out_dir.mkdir(parents=True, exist_ok=True)
        if getattr(self.synthesizer, "state", "ready") != "ready":
            if self.job:
                self.job.detail = "⏳ menunggu model selesai dimuat (sekali saja)…"
            self.synthesizer.load()          # outside the take timer so the ETA stays honest
        with tempfile.TemporaryDirectory() as tmp:
            for take in range(1, int(takes) + 1):
                self._check_stop()
                if self.job:
                    self.job.detail = f"{detail} · v{take}"
                t0 = time.monotonic()
                raw = Path(tmp) / "raw.wav"
                generate(raw)
                out = out_dir / f"{stem}_v{take}.wav"
                audio.postprocess(raw, out)
                secs = time.monotonic() - t0
                if self.job:
                    self.job.take_done(secs)
                self.log(f"  ✓ {out.name} ({secs:.1f} dtk)")
                yield out

    def iter_synthesize(self, voice: str, expression: str, text: str, takes: int = 2, steps: int = 20,
                        out_dir: Path | None = None, prefix: str = "", label: str | None = None) -> Iterator[Path]:
        if self.synthesizer is None:
            raise RuntimeError("No synthesizer loaded")
        ref = self.library.voices[voice][expression]
        stem = f"{prefix}{slugify(label or voice)}-{expression}_{slugify(text, 28) or 'vo'}"
        yield from self._iter_render(lambda raw: self.synthesizer(text, ref.wav, ref.transcript, int(steps), raw),
                                     takes, out_dir or self._today() / "single", stem,
                                     f"{label or voice} ({voice}/{expression}): {text[:60]}")

    def synthesize(self, *args, **kwargs) -> list[Path]:
        return list(self.iter_synthesize(*args, **kwargs))

    def iter_single(self, voice: str, expression: str, text: str, takes: int = 2, steps: int = 20,
                    words: bool = False) -> Iterator[Path]:
        """Yield each take. With `words`, also write `<take>.words.srt`, `.captions.srt` and `.json` next to it."""
        with self._job("Satu kalimat", takes):
            for path in self.iter_synthesize(voice, expression, text.strip(), takes, steps,
                                             prefix=dt.datetime.now().strftime("%H%M%S_")):
                if words:
                    self.job.detail = f"timestamp per kata · {path.name}"
                    captions.caption_take(path, text.strip(), self.aligner())
                yield path

    def synthesize_single(self, voice: str, expression: str, text: str, takes: int = 2, steps: int = 20,
                          words: bool = False) -> list[Path]:
        return list(self.iter_single(voice, expression, text, takes, steps, words))

    # ---- timestamps ----------------------------------------------------------------------
    def caption_audio(self, audio_file: str | Path, text: str) -> list[Path]:
        """Word timestamps for any audio + its exact text (e.g. an edited final mix).
        Copies the audio to output/<date>/captions/ and writes .words.srt, .captions.srt and .json next to it."""
        text = " ".join((text or "").split())
        if not audio_file or not text:
            raise ValueError("Upload audio dan isi teksnya.")
        src = Path(audio_file)
        out = self._today() / "captions" / f"{dt.datetime.now():%H%M%S}_{slugify(src.stem, 32) or 'audio'}.wav"
        with self._job("Caption", 0):
            self.job.detail = f"timestamp per kata · {src.name}"
            audio.to_mono_wav(src, out)
            files = captions.caption_take(out, text, self.aligner())
        return [out, *files]

    def aligner(self):
        if self._aligner is None:
            from .align import WordAligner
            self._aligner = WordAligner()
        if getattr(self._aligner, "_model", True) is None:
            self.log("⏳ Memuat model timestamp per kata (sekali saja, ±1,2 GB)…")
        return self._aligner

    # ---- voice design --------------------------------------------------------------------
    def can_design(self) -> bool:
        return callable(getattr(self.synthesizer, "design", None))

    def iter_design(self, description: str, text: str, takes: int = 2, steps: int = 20) -> Iterator[Path]:
        """Yield takes of `text` spoken by a new voice described in `description`."""
        description, text = description.strip(), text.strip()
        if not description or not text:
            raise ValueError("Deskripsi suara dan kalimat wajib diisi.")
        if not self.can_design():
            raise RuntimeError("Synthesizer does not support voice design")
        out_dir = self._today() / "design"
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{dt.datetime.now():%H%M%S}_{slugify(description, 32) or 'voice'}"
        (out_dir / f"{stem}.json").write_text(
            json.dumps({"description": description, "text": text}, ensure_ascii=False, indent=2), encoding="utf-8")
        with self._job("Desain suara", takes):
            yield from self._iter_render(lambda raw: self.synthesizer.design(description, text, int(steps), raw),
                                         takes, out_dir, stem, f"desain: {description[:60]}")

    def design_voice(self, description: str, text: str, takes: int = 2, steps: int = 20) -> list[Path]:
        return list(self.iter_design(description, text, takes, steps))

    def save_design(self, take: str | Path, voice: str, expression: str, description: str, text: str) -> Path:
        """Store a designed take as a reference: voices/<voice>/<expression>.wav + .txt (+ .design.json)."""
        vdir = self.add_reference(voice, expression or "netral", take, text)
        meta = vdir / f"{slugify(expression or 'netral')}.design.json"
        meta.write_text(json.dumps({"description": description.strip(), "text": text.strip()},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
        return vdir

    # ---- scripts -------------------------------------------------------------------------
    def parse(self, script: str, default_voice: str) -> list[Line]:
        return parse_script(script, default_voice, self.library.voices)

    def iter_script(self, script: str, default_voice: str, takes: int = 2, steps: int = 20,
                    gap_ms: int = 300, words: bool = False) -> Iterator[tuple[str, ScriptResult]]:
        """Yield ("take", partial_result) after every take, then ("done" | "stopped", final_result).
        The final result includes `mix`: v1 of every line joined into one WAV with SRT/JSON timings."""
        lines = self.parse(script, default_voice)
        if not lines:
            raise ValueError("Naskah kosong.")
        unknown = sorted({ln.voice for ln in lines if ln.voice not in self.library.voices})
        if unknown:
            raise ValueError(f"Suara tidak ditemukan: {unknown}. Yang ada: {self.voice_names()}. "
                             f"Cek baris @Tokoh = suara.")
        run_dir = self._today() / dt.datetime.now().strftime("script-%H%M%S")
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "script.txt").write_text(script, encoding="utf-8")
        result = ScriptResult(run_dir, [], [], run_dir / "all-takes.zip")
        meta = []
        state = "done"
        try:
            with self._job(f"Naskah {len(lines)} baris", len(lines) * int(takes)):
                for i, ln in enumerate(lines, start=1):
                    expr, warning = self.resolve_expression(ln.voice, ln.expression)
                    result.log.append(f"{i:03d} {ln.character} ({ln.voice}/{expr}) {ln.text}"
                                      + (f"   ⚠️ {warning}" if warning else ""))
                    meta.append({"index": i, "character": ln.character, "voice": ln.voice, "expression": expr,
                                 "text": ln.text})
                    (run_dir / "lines.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                        encoding="utf-8")
                    for path in self.iter_synthesize(ln.voice, expr, ln.text, takes, steps, run_dir,
                                                     prefix=f"{i:03d}_", label=ln.character):
                        result.files.append(path)
                        yield "take", result
                result.mix = self._mix(run_dir, {}, gap_ms, words)
        except Stopped:
            state = "stopped"
            result.mix = self._mix(run_dir, {}, gap_ms, False)      # quick partial mix, no word alignment
        self._write_zip(run_dir, result.archive)
        yield state, result

    def run_script(self, script: str, default_voice: str, takes: int = 2, steps: int = 20, gap_ms: int = 300,
                   words: bool = False) -> ScriptResult:
        result = None
        for _, result in self.iter_script(script, default_voice, takes, steps, gap_ms, words):
            pass
        return result

    def remix(self, run_dir: str | Path, picks: dict[int, int] | None = None, gap_ms: int = 300,
              words: bool = False) -> MixResult:
        """Re-join a finished script with other takes (`{line: take}`), no GPU synthesis needed."""
        run_dir = Path(run_dir)
        if not (run_dir / "lines.json").exists():
            raise ValueError("Folder naskah tidak dikenali (lines.json tidak ada).")
        with self._job("Gabung ulang", 0):
            mix = self._mix(run_dir, picks or {}, gap_ms, words)
        self._write_zip(run_dir, run_dir / "all-takes.zip")
        return mix

    def _mix(self, run_dir: Path, picks: dict[int, int], gap_ms: int, words: bool) -> MixResult | None:
        meta = json.loads((run_dir / "lines.json").read_text(encoding="utf-8")) if (run_dir / "lines.json").exists() else []
        segments = []
        for m in meta:
            i = m["index"]
            want = picks.get(i, 1)
            take = next(iter(sorted(run_dir.glob(f"{i:03d}_*_v{want}.wav"))), None)
            if take is None:
                if i in picks:
                    self.log(f"  ⚠️ baris {i} tidak punya v{want}, pakai v1")
                take = next(iter(sorted(run_dir.glob(f"{i:03d}_*_v1.wav"))), None)
            if take is None:
                continue                                           # line never rendered (stopped early)
            segments.append(Segment(i, m["character"], m["voice"], m["expression"], m["text"], take.name))
        if not segments:
            return None
        if self.job:
            self.job.detail = "menggabungkan audio" + (" + timestamp per kata" if words else "")
        mix = captions.build_mix(segments, run_dir, run_dir / "mix", int(gap_ms), self.aligner() if words else None)
        self.log(f"  🎬 {mix.wav.name} ({len(segments)} baris" + (", per kata" if words else "") + ")")
        return mix

    @staticmethod
    def _write_zip(run_dir: Path, archive: Path) -> None:
        files = sorted(run_dir.glob("[0-9][0-9][0-9]_*.wav")) + sorted(run_dir.glob("mix.*"))
        files += [p for p in (run_dir / "script.txt",) if p.exists()]
        with zipfile.ZipFile(archive, "w") as zf:
            for f in files:
                zf.write(f, f.name)


def parse_picks(text: str) -> dict[int, int]:
    """'3=2, 7=3' → {3: 2, 7: 3} (line number = take number)."""
    picks = {}
    for part in re.split(r"[,\s]+", text or ""):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)[=:v](\d+)", part.strip().lower())
        if not m:
            raise ValueError(f'Format pilihan salah: "{part}". Contoh: 3=2, 7=3')
        picks[int(m.group(1))] = int(m.group(2))
    return picks


def _fmt_secs(secs: float) -> str:
    secs = int(round(secs))
    return f"{secs // 60}:{secs % 60:02d}"
