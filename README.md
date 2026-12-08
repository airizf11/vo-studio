# VO Studio

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/<github-user>/vo-studio/blob/main/notebooks/colab.ipynb)

Voice-over studio built on [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) (Apache-2.0).
Clone consenting voices from short reference recordings, **one recording per expression**, then generate single
lines or whole multi-character scripts from a Gradio web app. Runs on free Google Colab, a local GPU machine, or a server.

## Quick start

### Google Colab (no install)
Click **Open in Colab** → `Runtime → Change runtime type → T4 GPU` → `Run all` → open the `gradio.live` link.
Your voices and results stay in your own Google Drive (`MyDrive/vo-studio/` by default).

### Local / server (NVIDIA GPU)
```bash
pip install git+https://github.com/<github-user>/vo-studio
vo-studio --data ./data            # then open http://127.0.0.1:7860
vo-studio --data ./data --share    # public gradio.live link
```
Requires Python ≥ 3.10 and `ffmpeg` on PATH. To keep data in Google Drive, point `--data` at a folder synced by
Google Drive for Desktop. No extra connector needed.

### Hardware
| Setup | Status |
|---|---|
| NVIDIA T4 (Colab free, ~15 GB VRAM), float32 | ✅ tested: dozens of lines in a few minutes |
| NVIDIA Ampere or newer (RTX 30xx/40xx…), bfloat16 | expected to work; untested |
| Apple Silicon, 8 GB RAM | runs but impractically slow (~10 min per 3 s of audio) |

## Data folder
```
<data>/
├── voices/
│   └── <name>/
│       ├── <expression>.wav     # 12–18 s reference clip, one emotion throughout
│       └── <expression>.txt     # exact transcript of that clip
└── output/<YYYY-MM-DD>/
    ├── single/                  # one-off lines
    └── script-<HHMMSS>/         # numbered takes + script.txt + all-takes.zip
```
- Names are lowercased; spaces become `-`.
- A `.txt` without audio is listed as "not recorded yet". Audio without `.txt` is skipped with a warning.
- You can also add voices/expressions from the **Suara** tab in the app.

## Script syntax
```
@Nara = dinda                        cast character → voice
@Raka = riziyan
[Nara/sedih] Aku nggak nyangka kamu tega.
[Raka/marah] Kamu yang mulai duluan!
Untagged lines inherit the previous speaker and expression.
[hangat] Expression only = same speaker.
```
If a voice lacks the requested expression, it falls back to `netral` → `hangat` → `datar` → first available, with a warning.

## Tips for references (learned the hard way)
- Keep **one emotion from start to end**; mixed energy gives a "half-hearted" clone.
- Act ~20% stronger than natural; the model tends to flatten.
- The transcript must match **exactly** what was said.
- Generation is stochastic: make 2–3 takes and pick by ear.
- Don't add emotion descriptions to the text in cloning mode; it reduces similarity.

## Project layout
```
src/vo_studio/     package: studio.py (core, model-agnostic), engine.py (VoxCPM2), app.py (Gradio), cli.py
tests/             python3 -m unittest discover -s tests   (needs only ffmpeg)
notebooks/         colab.ipynb (launcher), tools/migrate-drive.ipynb (one-off), archive/
scripts/           notebook generators (python3 scripts/build_colab.py)
docs/              model notes, expression map + recording scripts
```

## Ethics
Only clone your own voice or voices whose owners have explicitly agreed. Label published content as AI-generated.
Voice recordings are personal data: they are git-ignored and never belong in this repo.

## License
MIT. See [LICENSE](LICENSE). VoxCPM2 model weights are licensed separately by OpenBMB (Apache-2.0).
