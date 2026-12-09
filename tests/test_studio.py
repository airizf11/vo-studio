"""Tests that need only ffmpeg (no GPU, no model). Run: python3 -m unittest discover -s tests"""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from vo_studio.script import Line, parse_script  # noqa: E402
from vo_studio.studio import Studio  # noqa: E402
from vo_studio.textutil import slugify  # noqa: E402


def make_tone(path: Path, seconds: float = 1.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}",
                    "-ac", "2", "-ar", "44100", str(path)], check=True)


class FakeSynth:
    def __init__(self):
        self.calls = []

    def __call__(self, text, reference_wav, transcript, steps, out_wav):
        self.calls.append((text, Path(reference_wav).name, transcript, steps))
        make_tone(Path(out_wav), 0.5)

    def design(self, description, text, steps, out_wav):
        self.calls.append(("design", description, text, steps))
        make_tone(Path(out_wav), 0.5)


class FakeAligner:
    """Spreads words evenly over the take (enough to test plumbing)."""
    _model = object()

    def __init__(self):
        self.calls = 0

    def align(self, wav, text):
        from vo_studio.align import proportional_words
        from vo_studio.audio import read_mono
        self.calls += 1
        return proportional_words(text.split(), len(read_mono(Path(wav), 16000)) / 16000)


class TestText(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Bapak Tua"), "bapak-tua")
        self.assertEqual(slugify("  Halo, Dunia!  "), "halo-dunia")
        self.assertEqual(slugify("abc def ghi", 6), "abc-de")
        self.assertEqual(slugify(None), "")


class TestScript(unittest.TestCase):
    def test_cast_tags_and_inheritance(self):
        script = """
        @Sari = Dinda
        [Sari/sedih] A.
        B.
        [hangat] C.
        [Raka/marah] D.
        [Sari]
        E.
        """
        self.assertEqual(parse_script(script, "andi", {"andi", "dinda"}), [
            Line("Sari", "dinda", "sedih", "A."),
            Line("Sari", "dinda", "sedih", "B."),
            Line("Sari", "dinda", "hangat", "C."),
            Line("Raka", "raka", "marah", "D."),
            Line("Sari", "dinda", None, "E."),
        ])

    def test_default_voice_and_known_voice_tag(self):
        lines = parse_script("Halo.\n[dinda] Hai.\n[ceria] Yey.", "andi", {"andi", "dinda"})
        self.assertEqual(lines, [Line("andi", "andi", None, "Halo."), Line("dinda", "dinda", None, "Hai."),
                                 Line("dinda", "dinda", "ceria", "Yey.")])


class StudioCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data = root / "data"
        v = self.data / "voices"
        make_tone(v / "andi" / "netral.wav"); (v / "andi" / "netral.txt").write_text("netral transcript")
        make_tone(v / "andi" / "sedih.m4a"); (v / "andi" / "sedih.txt").write_text("sedih transcript")
        (v / "andi" / "marah.txt").write_text("not recorded yet")
        make_tone(v / "Dinda" / "ceria.wav")
        (v / "Dinda" / "ceria.txt").write_text("ceria transcript")
        make_tone(v / "dinda-no-txt" / "x.wav")
        self.synth = FakeSynth()
        self.studio = Studio(self.data, self.synth, cache_dir=root / "cache", default_voice="andi")

    def tearDown(self):
        self.tmp.cleanup()


class TestStudio(StudioCase):
    def test_scan(self):
        lib = self.studio.library
        self.assertEqual(set(lib.voices), {"andi", "dinda"})
        self.assertEqual(set(lib.voices["andi"]), {"netral", "sedih"})
        self.assertEqual(lib.pending, ["andi/marah"])
        self.assertEqual(lib.missing_transcript, ["dinda-no-txt/x.wav"])
        self.assertEqual(self.studio.voice_names()[0], "andi")
        self.assertTrue(lib.voices["andi"]["sedih"].wav.exists())

    def test_resolve_expression_fallback(self):
        self.assertEqual(self.studio.resolve_expression("andi", "sedih"), ("sedih", ""))
        expr, warn = self.studio.resolve_expression("andi", "manja")
        self.assertEqual(expr, "netral"); self.assertIn("manja", warn)
        self.assertEqual(self.studio.resolve_expression("dinda", None), ("ceria", ""))

    def test_run_script(self):
        res = self.studio.run_script("@Sari = dinda\n[Sari/ceria] Halo!\n[andi/sedih] Hiks.\n[manja] Ih.", "andi", takes=2)
        self.assertEqual(len(res.files), 6)
        self.assertTrue(all(f.exists() for f in res.files))
        self.assertTrue(res.files[0].name.startswith("001_sari-ceria_halo_v1"))
        self.assertIn("⚠️", res.log[2])
        self.assertEqual((res.run_dir / "script.txt").read_text().splitlines()[0], "@Sari = dinda")
        names = zipfile.ZipFile(res.archive).namelist()
        self.assertEqual(len([n for n in names if n[:3].isdigit()]), 6)
        self.assertIn("script.txt", names)
        self.assertEqual(self.synth.calls[2], ("Hiks.", "andi__sedih.wav", "sedih transcript", 20))

    def test_unknown_voice(self):
        with self.assertRaises(ValueError):
            self.studio.run_script("[budi/netral] Halo.", "andi")

    def test_design_and_save(self):
        self.assertTrue(self.studio.can_design())
        takes = self.studio.design_voice("an old man, hoarse voice", "Dulu kampung ini sepi.", takes=3)
        self.assertEqual(len(takes), 3)
        self.assertTrue(all(t.exists() and t.parent.name == "design" for t in takes))
        self.assertEqual(self.synth.calls[-1], ("design", "an old man, hoarse voice", "Dulu kampung ini sepi.", 20))
        self.assertEqual(len(list(takes[0].parent.glob("*.json"))), 1)
        self.studio.save_design(takes[1], "Kakek", "", "an old man, hoarse voice", "Dulu kampung ini sepi.")
        lib = self.studio.refresh()
        self.assertEqual(lib.voices["kakek"]["netral"].transcript, "Dulu kampung ini sepi.")
        self.assertTrue((self.data / "voices/kakek/netral.design.json").exists())
        self.assertNotIn("kakek/netral.design", lib.pending)

    def test_design_requires_input_and_support(self):
        with self.assertRaises(ValueError):
            self.studio.design_voice("", "teks")
        self.studio.synthesizer = lambda *a: None
        self.assertFalse(self.studio.can_design())

    def test_stop_mid_script_keeps_partial_results(self):
        studio = self.studio
        original = self.synth.__call__

        def stop_after_two(text, ref, transcript, steps, out):
            original(text, ref, transcript, steps, out)
            self.assertIn("Sibuk", studio.status_text())
            if len([c for c in self.synth.calls if c[0] != "design"]) == 2:
                studio.request_stop()

        studio.synthesizer = stop_after_two
        events = list(studio.iter_script("[andi/netral] a.\n[andi/sedih] b.\n[andi/netral] c.", "andi", takes=2))
        state, result = events[-1]
        self.assertEqual(state, "stopped")
        self.assertEqual(len(result.files), 2)          # current take finished, nothing after it
        names = zipfile.ZipFile(result.archive).namelist()
        self.assertEqual(len([n for n in names if n[:3].isdigit()]), 2)
        self.assertIn("mix.wav", names)                  # partial mix of the finished line
        self.assertIsNone(studio.job)
        self.assertIn("🟢", studio.status_text())
        self.assertTrue(any("dihentikan" in ln for ln in studio.log_lines))
        # next job runs normally (stop flag was cleared)
        self.assertEqual(len(studio.synthesize_single("andi", "netral", "lagi", takes=1)), 1)

    def test_progress_eta(self):
        from vo_studio.studio import JobStatus
        job = JobStatus("x", 4)
        self.assertIsNone(job.eta())
        job.take_done(2.0); job.take_done(4.0)
        self.assertEqual(job.eta(), 6.0)

    def test_add_reference(self):
        src = Path(self.tmp.name) / "upload.wav"; make_tone(src)
        self.studio.add_reference("Bapak Tua", "Netral", src, " halo pak ")
        self.studio.refresh()
        self.assertEqual(self.studio.library.voices["bapak-tua"]["netral"].transcript, "halo pak")


class TestAlign(unittest.TestCase):
    def test_ctc_align_finds_token_frames(self):
        import numpy as np
        from vo_studio.align import ctc_align, words_from_spans
        # vocab: 0 blank, 1 'a', 2 'b'. Frames: blank a a blank blank a b b blank
        path = [0, 1, 1, 0, 0, 1, 2, 2, 0]
        lp = np.full((len(path), 3), np.log(0.05))
        for t, k in enumerate(path):
            lp[t, k] = np.log(0.9)
        spans = ctc_align(lp, [1, 1, 2])       # "a" "ab": repeated 'a' needs the blank in between
        self.assertEqual(spans, [(1, 2), (5, 5), (6, 7)])
        words = words_from_spans(["A,", "ab", "12"], [1, 2, 0], spans, 0.02, 0.2)
        self.assertEqual([(w.text, w.start, w.end) for w in words],
                         [("A,", 0.02, 0.06), ("ab", 0.1, 0.16), ("12", 0.16, 0.2)])
        self.assertIsNone(ctc_align(lp[:2], [1, 1, 2]))        # too few frames for the text

    def test_srt_and_phrases(self):
        from vo_studio.align import Word
        from vo_studio.captions import phrases, srt_time, to_srt
        self.assertEqual(srt_time(3725.0456), "01:02:05,046")
        ws = [Word("Halo,", 0, 0.4), Word("apa", 0.5, 0.7), Word("kabar", 0.7, 1.0), Word("kamu?", 1.0, 1.4)]
        self.assertEqual(phrases(ws), [(0, 0.4, "Halo,"), (0.5, 1.4, "apa kabar kamu?")])
        self.assertTrue(to_srt([(0, 1.5, "hai")]).startswith("1\n00:00:00,000 --> 00:00:01,500\nhai\n"))

    def test_parse_picks(self):
        from vo_studio.studio import parse_picks
        self.assertEqual(parse_picks("3=2, 7:3 9v1"), {3: 2, 7: 3, 9: 1})
        self.assertEqual(parse_picks(""), {})
        with self.assertRaises(ValueError):
            parse_picks("tiga=dua")


class TestLazyAndMix(StudioCase):
    def test_lazy_synth_loads_once_and_reports_state(self):
        from vo_studio.studio import LazySynthesizer
        loads = []
        lazy = LazySynthesizer(lambda: loads.append(1) or self.synth)
        self.studio.synthesizer = lazy
        lazy.log = self.studio.log
        self.assertIn("belum dimuat", self.studio.status_text())
        self.assertTrue(self.studio.can_design())
        self.studio.synthesize_single("andi", "netral", "satu", takes=2)
        self.assertEqual(loads, [1])
        self.assertIn("🟢", self.studio.status_text())
        failing = LazySynthesizer(lambda: 1 / 0)
        failing.log = self.studio.log
        self.studio.synthesizer = failing
        with self.assertRaises(ZeroDivisionError):
            self.studio.synthesize_single("andi", "netral", "dua", takes=1)
        self.assertIn("gagal", self.studio.status_text())

    def test_script_mix_timeline_and_remix(self):
        import json
        res = self.studio.run_script("[andi/netral] Halo semua.\n[dinda/ceria] Hai juga!", "andi", takes=2,
                                     gap_ms=500)
        mix = res.mix
        tl = json.loads(mix.timeline.read_text())
        a, b = tl["lines"]
        self.assertEqual((a["start"], b["start"]), (0.0, round(a["end"] + 0.5, 3)))
        self.assertAlmostEqual(tl["duration"], b["end"], places=2)
        self.assertTrue(a["take"].endswith("_v1.wav"))
        self.assertIn("00:00:00,000 --> ", mix.srt.read_text())
        self.assertIn("mix.wav", zipfile.ZipFile(res.archive).namelist())
        self.assertIsNone(mix.words_srt)

        aligner = FakeAligner()
        self.studio._aligner = aligner
        mix2 = self.studio.remix(res.run_dir, {2: 2, 1: 3}, gap_ms=0, words=True)
        tl2 = json.loads(mix2.timeline.read_text())
        self.assertTrue(tl2["lines"][1]["take"].endswith("_v2.wav"))
        self.assertTrue(tl2["lines"][0]["take"].endswith("_v1.wav"))     # v3 missing → v1
        self.assertEqual([w["text"] for w in tl2["lines"][1]["words"]], ["Hai", "juga!"])
        self.assertGreaterEqual(tl2["lines"][1]["words"][0]["start"], tl2["lines"][1]["start"])
        self.assertIn("Hai juga!", mix2.captions_srt.read_text())
        self.assertEqual(aligner.calls, 2)
        self.studio.remix(res.run_dir, {}, words=False)
        self.assertFalse(mix2.words_srt.exists())                         # stale word captions removed

    def test_caption_any_audio(self):
        self.studio._aligner = FakeAligner()
        src = Path(self.tmp.name) / "final edit.m4a"; make_tone(src, 2.0)
        files = self.studio.caption_audio(src, "Halo  semua,\napa kabar?")
        self.assertEqual(files[0].parent.name, "captions")
        self.assertEqual([f.name.split("_", 1)[1] for f in files],
                         ["final-edit.wav", "final-edit.words.srt", "final-edit.captions.srt", "final-edit.json"])
        self.assertIn("Halo semua,", files[2].read_text())
        with self.assertRaises(ValueError):
            self.studio.caption_audio(src, "  ")

    def test_single_with_word_captions(self):
        self.studio._aligner = FakeAligner()
        take = self.studio.synthesize_single("andi", "netral", "Halo dunia", takes=1, words=True)[0]
        stem = take.with_suffix("")
        for suffix in (".words.srt", ".captions.srt"):
            self.assertTrue(stem.with_name(stem.name + suffix).exists())
        self.assertTrue(stem.with_suffix(".json").exists())


if __name__ == "__main__":
    unittest.main()
