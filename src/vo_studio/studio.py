"""Core studio: voice library on disk + synthesis orchestration. Model-agnostic."""
from __future__ import annotations

import datetime as dt
import os
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Protocol

from . import audio
from .script import Line, parse_script
from .textutil import slugify

AUDIO_EXT = ("wav", "m4a", "mp3", "aac", "flac", "ogg")
FALLBACK_EXPRESSIONS = ("netral", "hangat", "datar")


class Synthesizer(Protocol):
    def __call__(self, text: str, reference_wav: Path, transcript: str, steps: int, out_wav: Path) -> None:
        """Generate `text` in the voice/style of `reference_wav` and write a WAV to `out_wav`."""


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


@dataclass
class ScriptResult:
    run_dir: Path
    files: list[Path]
    log: list[str]
    archive: Path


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
                 cache_dir: str | Path | None = None, default_voice: str | None = None):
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

    # ---- synthesis -----------------------------------------------------------------------
    def _today(self) -> Path:
        return self.output_dir / dt.date.today().isoformat()

    def synthesize(self, voice: str, expression: str, text: str, takes: int = 2, steps: int = 20,
                   out_dir: Path | None = None, prefix: str = "", label: str | None = None) -> list[Path]:
        if self.synthesizer is None:
            raise RuntimeError("No synthesizer loaded")
        ref = self.library.voices[voice][expression]
        out_dir = out_dir or self._today() / "single"
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{prefix}{slugify(label or voice)}-{expression}_{slugify(text, 28) or 'vo'}"
        outputs = []
        with tempfile.TemporaryDirectory() as tmp:
            for take in range(1, int(takes) + 1):
                raw = Path(tmp) / "raw.wav"
                self.synthesizer(text, ref.wav, ref.transcript, int(steps), raw)
                out = out_dir / f"{stem}_v{take}.wav"
                audio.postprocess(raw, out)
                outputs.append(out)
        return outputs

    def synthesize_single(self, voice: str, expression: str, text: str, takes: int = 2, steps: int = 20) -> list[Path]:
        prefix = dt.datetime.now().strftime("%H%M%S_")
        return self.synthesize(voice, expression, text.strip(), takes, steps, prefix=prefix)

    def parse(self, script: str, default_voice: str) -> list[Line]:
        return parse_script(script, default_voice, self.library.voices)

    def run_script(self, script: str, default_voice: str, takes: int = 2, steps: int = 20,
                   track: Callable[[Iterable], Iterable] = lambda it: it) -> ScriptResult:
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
        files, log = [], []
        for i, ln in enumerate(track(lines), start=1):
            expr, warning = self.resolve_expression(ln.voice, ln.expression)
            files += self.synthesize(ln.voice, expr, ln.text, takes, steps, run_dir,
                                     prefix=f"{i:03d}_", label=ln.character)
            log.append(f"{i:03d} {ln.character} ({ln.voice}/{expr}) {ln.text}" + (f"   ⚠️ {warning}" if warning else ""))
        archive = run_dir / "all-takes.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for f in files:
                zf.write(f, f.name)
        return ScriptResult(run_dir, files, log, archive)
