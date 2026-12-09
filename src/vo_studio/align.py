"""Word timestamps by CTC forced alignment of the *known* text (no transcription, so no misheard words).

Uses a small multilingual wav2vec2 aligner (~1.2 GB, downloaded on first use). torch + transformers already come
with voxcpm, so no extra install. The alignment itself (`ctc_align`) is plain numpy and model-agnostic.
"""
from __future__ import annotations

import re
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ALIGN_MODEL = "MahmoudAshraf/mms-300m-1130-forced-aligner"
SAMPLE_RATE = 16000


@dataclass(frozen=True)
class Word:
    text: str      # word as written in the script (with punctuation)
    start: float   # seconds
    end: float


def normalize_word(word: str, vocab: dict[str, int]) -> list[int]:
    """Lowercase, strip accents, keep characters the aligner knows (a–z and ')."""
    plain = unicodedata.normalize("NFKD", word.lower())
    plain = plain.replace("’", "'")
    return [vocab[c] for c in plain if c in vocab and not unicodedata.combining(c)]


def ctc_align(log_probs: np.ndarray, tokens: list[int], blank: int = 0) -> list[tuple[int, int]] | None:
    """Viterbi CTC alignment. `log_probs` is (frames, vocab). Returns (first_frame, last_frame) per token,
    or None when the audio is too short for the text."""
    T, L = len(log_probs), len(tokens)
    if L == 0:
        return []
    ext = np.full(2 * L + 1, blank, dtype=np.int64)       # blank, t1, blank, t2, …, blank
    ext[1::2] = tokens
    S = len(ext)
    # a state may skip the preceding blank unless it repeats the previous token ("aa" needs a blank between)
    skip = np.zeros(S, dtype=bool)
    skip[3::2] = ext[3::2] != ext[1:-2:2]
    neg = -np.inf
    score = np.full(S, neg)
    score[0] = log_probs[0, ext[0]]
    score[1] = log_probs[0, ext[1]]
    back = np.zeros((T, S), dtype=np.int8)                 # 0 stay, 1 from s-1, 2 from s-2
    for t in range(1, T):
        stay = score
        step = np.concatenate(([neg], score[:-1]))
        jump = np.where(skip, np.concatenate(([neg, neg], score[:-2])), neg)
        cand = np.stack([stay, step, jump])
        back[t] = cand.argmax(0)
        score = cand.max(0) + log_probs[t, ext]
    end = S - 1 if score[S - 1] >= score[S - 2] else S - 2
    if not np.isfinite(score[end]):
        return None
    spans: list[list[int]] = [[-1, -1] for _ in range(L)]
    s = end
    for t in range(T - 1, -1, -1):
        if s % 2 == 1:                                     # token state
            k = s // 2
            spans[k][0] = t
            if spans[k][1] < 0:
                spans[k][1] = t
        s -= int(back[t, s])
    if any(a < 0 for a, _ in spans):
        return None
    return [(a, b) for a, b in spans]


def words_from_spans(words: list[str], token_counts: list[int], spans: list[tuple[int, int]],
                     secs_per_frame: float, duration: float) -> list[Word]:
    """Group token spans into words. Words with no alignable characters (e.g. digits) share the gap around them."""
    out: list[Word | None] = []
    k = 0
    for w, n in zip(words, token_counts):
        if n == 0:
            out.append(None)
            continue
        first, last = spans[k][0], spans[k + n - 1][1]
        out.append(Word(w, round(first * secs_per_frame, 3), round(min((last + 1) * secs_per_frame, duration), 3)))
        k += n
    return _fill_gaps(words, out, duration)


def proportional_words(words: list[str], duration: float) -> list[Word]:
    """Fallback: spread words over the audio by character count."""
    weights = [max(len(w), 1) for w in words]
    total, t, out = sum(weights), 0.0, []
    for w, n in zip(words, weights):
        d = duration * n / total
        out.append(Word(w, round(t, 3), round(t + d, 3)))
        t += d
    return out


def _fill_gaps(words: list[str], out: list[Word | None], duration: float) -> list[Word]:
    result: list[Word] = []
    i = 0
    while i < len(out):
        if out[i] is not None:
            result.append(out[i])
            i += 1
            continue
        j = i
        while j < len(out) and out[j] is None:
            j += 1
        start = result[-1].end if result else 0.0
        end = out[j].start if j < len(out) else duration
        step = (end - start) / (j - i)
        for n in range(i, j):
            a = start + step * (n - i)
            result.append(Word(words[n], round(a, 3), round(a + step, 3)))
        i = j
    return result


class WordAligner:
    """Loads the aligner model on first use; thread-safe."""

    def __init__(self, model_id: str = ALIGN_MODEL, device: str | None = None):
        self.model_id = model_id
        self.device = device
        self._lock = threading.Lock()
        self._model = None
        self.vocab: dict[str, int] = {}
        self.blank = 0

    def _load(self) -> None:
        import torch
        from transformers import AutoModelForCTC, AutoTokenizer

        self.device = self.device or ("cuda" if torch.cuda.is_available() else "cpu")
        tok = AutoTokenizer.from_pretrained(self.model_id)
        self.vocab = {k: v for k, v in tok.get_vocab().items() if len(k) == 1}
        self.blank = tok.get_vocab().get("<blank>", tok.pad_token_id or 0)
        self._model = AutoModelForCTC.from_pretrained(self.model_id).to(self.device).eval()

    def _log_probs(self, samples: np.ndarray) -> np.ndarray:
        import torch

        x = (samples - samples.mean()) / np.sqrt(samples.var() + 1e-7)        # Wav2Vec2 do_normalize
        with torch.inference_mode():
            logits = self._model(torch.from_numpy(x).float()[None].to(self.device)).logits[0]
            return torch.log_softmax(logits.float(), dim=-1).cpu().numpy()

    def align(self, wav: str | Path, text: str) -> list[Word]:
        from . import audio

        words = re.findall(r"\S+", text)
        if not words:
            return []
        samples = audio.read_mono(Path(wav), SAMPLE_RATE)
        duration = len(samples) / SAMPLE_RATE
        with self._lock:
            if self._model is None:
                self._load()
            log_probs = self._log_probs(samples)
        token_ids = [normalize_word(w, self.vocab) for w in words]
        tokens = [t for ids in token_ids for t in ids]
        spans = ctc_align(log_probs, tokens, self.blank)
        if not spans:
            return proportional_words(words, duration)
        return words_from_spans(words, [len(ids) for ids in token_ids], spans, duration / len(log_probs), duration)
