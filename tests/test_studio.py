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


class TestText(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Bapak Tua"), "bapak-tua")
        self.assertEqual(slugify("  Halo, Dunia!  "), "halo-dunia")
        self.assertEqual(slugify("abc def ghi", 6), "abc-de")
        self.assertEqual(slugify(None), "")


class TestScript(unittest.TestCase):
    def test_cast_tags_and_inheritance(self):
        script = """
        @Nara = Dinda
        [Nara/sedih] A.
        B.
        [hangat] C.
        [Raka/marah] D.
        [Nara]
        E.
        """
        self.assertEqual(parse_script(script, "riziyan", {"riziyan", "dinda"}), [
            Line("Nara", "dinda", "sedih", "A."),
            Line("Nara", "dinda", "sedih", "B."),
            Line("Nara", "dinda", "hangat", "C."),
            Line("Raka", "raka", "marah", "D."),
            Line("Nara", "dinda", None, "E."),
        ])

    def test_default_voice_and_known_voice_tag(self):
        lines = parse_script("Halo.\n[dinda] Hai.\n[ceria] Yey.", "riziyan", {"riziyan", "dinda"})
        self.assertEqual(lines, [Line("riziyan", "riziyan", None, "Halo."), Line("dinda", "dinda", None, "Hai."),
                                 Line("dinda", "dinda", "ceria", "Yey.")])


class TestStudio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data = root / "data"
        v = self.data / "voices"
        make_tone(v / "riziyan" / "netral.wav"); (v / "riziyan" / "netral.txt").write_text("netral transcript")
        make_tone(v / "riziyan" / "sedih.m4a"); (v / "riziyan" / "sedih.txt").write_text("sedih transcript")
        (v / "riziyan" / "marah.txt").write_text("not recorded yet")
        make_tone(v / "Dinda" / "ceria.wav")
        (v / "Dinda" / "ceria.txt").write_text("ceria transcript")
        make_tone(v / "dinda-no-txt" / "x.wav")
        self.synth = FakeSynth()
        self.studio = Studio(self.data, self.synth, cache_dir=root / "cache", default_voice="riziyan")

    def tearDown(self):
        self.tmp.cleanup()

    def test_scan(self):
        lib = self.studio.library
        self.assertEqual(set(lib.voices), {"riziyan", "dinda"})
        self.assertEqual(set(lib.voices["riziyan"]), {"netral", "sedih"})
        self.assertEqual(lib.pending, ["riziyan/marah"])
        self.assertEqual(lib.missing_transcript, ["dinda-no-txt/x.wav"])
        self.assertEqual(self.studio.voice_names()[0], "riziyan")
        self.assertTrue(lib.voices["riziyan"]["sedih"].wav.exists())

    def test_resolve_expression_fallback(self):
        self.assertEqual(self.studio.resolve_expression("riziyan", "sedih"), ("sedih", ""))
        expr, warn = self.studio.resolve_expression("riziyan", "manja")
        self.assertEqual(expr, "netral"); self.assertIn("manja", warn)
        self.assertEqual(self.studio.resolve_expression("dinda", None), ("ceria", ""))

    def test_run_script(self):
        res = self.studio.run_script("@Nara = dinda\n[Nara/ceria] Halo!\n[riziyan/sedih] Hiks.\n[manja] Ih.", "riziyan", takes=2)
        self.assertEqual(len(res.files), 6)
        self.assertTrue(all(f.exists() for f in res.files))
        self.assertTrue(res.files[0].name.startswith("001_nara-ceria_halo_v1"))
        self.assertIn("⚠️", res.log[2])
        self.assertEqual((res.run_dir / "script.txt").read_text().splitlines()[0], "@Nara = dinda")
        self.assertEqual(len(zipfile.ZipFile(res.archive).namelist()), 6)
        self.assertEqual(self.synth.calls[2], ("Hiks.", "riziyan__sedih.wav", "sedih transcript", 20))

    def test_unknown_voice(self):
        with self.assertRaises(ValueError):
            self.studio.run_script("[budi/netral] Halo.", "riziyan")

    def test_add_reference(self):
        src = Path(self.tmp.name) / "upload.wav"; make_tone(src)
        self.studio.add_reference("Bapak Tua", "Netral", src, " halo pak ")
        self.studio.refresh()
        self.assertEqual(self.studio.library.voices["bapak-tua"]["netral"].transcript, "halo pak")


if __name__ == "__main__":
    unittest.main()
