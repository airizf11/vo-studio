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


class TestStudio(unittest.TestCase):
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
        self.assertEqual(len(zipfile.ZipFile(res.archive).namelist()), 6)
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
        self.assertEqual(len(zipfile.ZipFile(result.archive).namelist()), 2)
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


if __name__ == "__main__":
    unittest.main()
