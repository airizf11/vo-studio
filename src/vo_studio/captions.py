"""Timelines and subtitles: join script takes into one audio file and write SRT/JSON with exact timings."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import audio
from .align import Word

MIX_RATE = 48000
CAPTION_MAX_WORDS = 5


@dataclass
class Segment:
    index: int
    character: str
    voice: str
    expression: str
    text: str
    take: str            # file name of the take used
    start: float = 0.0
    end: float = 0.0
    words: list[Word] = field(default_factory=list)


@dataclass
class MixResult:
    wav: Path
    srt: Path                     # one cue per script line
    timeline: Path                # JSON: lines (+ words) with start/end in seconds
    words_srt: Path | None = None   # one cue per word
    captions_srt: Path | None = None  # short phrases built from word timings

    def files(self) -> list[Path]:
        return [p for p in (self.wav, self.srt, self.timeline, self.words_srt, self.captions_srt) if p]


def srt_time(secs: float) -> str:
    ms = int(round(max(secs, 0) * 1000))
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(cues: list[tuple[float, float, str]]) -> str:
    return "".join(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n" for i, (a, b, text) in enumerate(cues, 1))


def phrases(words: list[Word], max_words: int = CAPTION_MAX_WORDS) -> list[tuple[float, float, str]]:
    """Group words into short caption phrases, breaking after punctuation or `max_words` words."""
    cues, group = [], []
    for w in words:
        group.append(w)
        if len(group) >= max_words or w.text[-1:] in ".,!?;:…":
            cues.append((group[0].start, group[-1].end, " ".join(x.text for x in group)))
            group = []
    if group:
        cues.append((group[0].start, group[-1].end, " ".join(x.text for x in group)))
    return cues


def _word_dicts(words: list[Word]) -> list[dict]:
    return [asdict(w) for w in words]


def write_word_captions(stem: Path, words: list[Word]) -> tuple[Path, Path]:
    """Write `<stem>.words.srt` and `<stem>.captions.srt`."""
    words_srt = stem.with_name(stem.name + ".words.srt")
    captions_srt = stem.with_name(stem.name + ".captions.srt")
    words_srt.write_text(to_srt([(w.start, w.end, w.text) for w in words]), encoding="utf-8")
    captions_srt.write_text(to_srt(phrases(words)), encoding="utf-8")
    return words_srt, captions_srt


def caption_take(wav: Path, text: str, aligner) -> list[Path]:
    """Word timestamps for a single take → `<take>.words.srt`, `<take>.captions.srt`, `<take>.json`."""
    words = aligner.align(wav, text)
    stem = wav.with_suffix("")
    words_srt, captions_srt = write_word_captions(stem, words)
    meta = stem.with_suffix(".json")
    meta.write_text(json.dumps({"audio": wav.name, "text": text, "words": _word_dicts(words)},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    return [words_srt, captions_srt, meta]


def build_mix(segments: list[Segment], takes_dir: Path, out_stem: Path, gap_ms: int = 300,
              aligner=None) -> MixResult:
    """Concatenate takes with `gap_ms` of silence between lines; write WAV + SRT + timeline JSON
    (+ word-level SRTs when an aligner is given). Timings come from the actual sample counts."""
    import numpy as np

    gap = np.zeros(int(MIX_RATE * max(gap_ms, 0) / 1000), dtype=np.float32)
    parts, t = [], 0.0
    for n, seg in enumerate(segments):
        samples = audio.read_mono(takes_dir / seg.take, MIX_RATE)
        if n:
            parts.append(gap)
            t += len(gap) / MIX_RATE
        seg.start, seg.end = round(t, 3), round(t + len(samples) / MIX_RATE, 3)
        if aligner is not None:
            seg.words = [Word(w.text, round(w.start + seg.start, 3), round(w.end + seg.start, 3))
                         for w in aligner.align(takes_dir / seg.take, seg.text)]
        parts.append(samples)
        t += len(samples) / MIX_RATE
    mix = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    result = MixResult(out_stem.with_suffix(".wav"), out_stem.with_suffix(".srt"), out_stem.with_suffix(".json"))
    audio.write_wav(result.wav, mix, MIX_RATE)
    result.srt.write_text(to_srt([(s.start, s.end, s.text) for s in segments]), encoding="utf-8")
    timeline = {
        "audio": result.wav.name, "sample_rate": MIX_RATE, "duration": round(len(mix) / MIX_RATE, 3), "gap_ms": gap_ms,
        "lines": [{**{k: v for k, v in asdict(s).items() if k != "words"},
                   **({"words": _word_dicts(s.words)} if aligner is not None else {})} for s in segments],
    }
    result.timeline.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    if aligner is not None:
        result.words_srt, result.captions_srt = write_word_captions(out_stem, [w for s in segments for w in s.words])
    else:                                       # drop word files from an earlier mix so they don't go stale
        for suffix in (".words.srt", ".captions.srt"):
            out_stem.with_name(out_stem.name + suffix).unlink(missing_ok=True)
    return result
