# VO Studio

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/airizf11/vo-studio/blob/main/notebooks/colab.ipynb)

Voice-over studio built on [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) (Apache-2.0).
Clone consenting voices from short reference recordings, **one recording per expression**, then generate single
lines or whole multi-character scripts from a Gradio web app. Runs on free Google Colab, a local GPU machine, or a server.

## Quick start

### Google Colab (no install)
Click **Open in Colab** → `Runtime → Change runtime type → T4 GPU` → `Run all` → open the `gradio.live` link.
Your voices and results stay in your own Google Drive (`MyDrive/vo-studio/` by default).

### Local / server (NVIDIA GPU)
```bash
pip install git+https://github.com/airizf11/vo-studio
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
@Sari = dinda                        cast character → voice
@Raka = andi
[Sari/sedih] Aku nggak nyangka kamu tega.
[Raka/marah] Kamu yang mulai duluan!
Untagged lines inherit the previous speaker and expression.
[hangat] Expression only = same speaker.
```
If a voice lacks the requested expression, it falls back to `netral` → `hangat` → `datar` → first available, with a warning.

## Startup and model loading
The web UI starts immediately; the model loads **in the background** and the header shows `⏳ Memuat model…` until it is
ready. Clicking Generate earlier simply waits for it. With `vo-studio --lazy` the model loads only on the first Generate
(saves RAM/VRAM on shared machines). Adding voices and writing scripts never need the model.

## Mixdown, subtitles and word timestamps
After a script run, **v1 of every line** is joined into `mix.wav` with a configurable gap, plus:
- `mix.srt`: one cue per line, timings exact to the sample (no model involved);
- `mix.json`: timeline for editors or other AI tools (line, character, voice, expression, take, start/end).

Pick other takes without re-generating: `3=2, 7=3` → **Gabung ulang**.

Tick **Timestamp per kata** (script or single line) to also get `*.words.srt` (one cue per word), `*.captions.srt`
(short phrases for social video) and word timings in the JSON. This uses CTC forced alignment of the known text
([MahmoudAshraf/mms-300m-1130-forced-aligner](https://huggingface.co/MahmoudAshraf/mms-300m-1130-forced-aligner),
~1.2 GB, downloaded on first use; torch/transformers already come with voxcpm). Because the text is known, there are
no misheard words; word starts typically land within a few tens of milliseconds. The **Caption** tab does the same for any audio plus
its exact text, e.g. a final mix you edited elsewhere (timings change after editing). Numbers written as digits can't be
aligned and are spread over the gap between neighbours, so spell them out (`lima belas ribu`).

## Status, log and Stop
All tabs and devices share **one model and one queue**. The header shows what is running (job, take n/total, elapsed,
ETA) and a live log; the same log is printed in the Colab cell. **⏹ Stop** ends the running job after the current take
(partial results are kept, scripts still get a zip). For a hard reset, restart the Colab runtime.

## Voice design (fictional voices)
The **Desain suara** tab creates a brand-new voice from a text description (VoxCPM2 voice design, no recording needed),
e.g. `an old Indonesian man, hoarse slow voice, warm`. Generate a few takes, then save the best one as
`voices/<name>/<expression>.wav + .txt` (the description is kept in `<expression>.design.json`).
From then on the voice works like any other: cast it in scripts with `@Kakek = kakek`.
Use it for fictional characters; don't describe or imitate specific real people.

## Tips for references (learned the hard way)
- Keep **one emotion from start to end**; mixed energy gives a "half-hearted" clone.
- Act ~20% stronger than natural; the model tends to flatten.
- The transcript must match **exactly** what was said.
- Generation is stochastic: make 2–3 takes and pick by ear.
- Don't add emotion descriptions to the text in cloning mode; it reduces similarity.

## Project layout
```
src/vo_studio/     package: studio.py (core, model-agnostic), engine.py (VoxCPM2), app.py (Gradio), cli.py,
                   captions.py (mixdown + SRT/JSON), align.py (word timestamps)
tests/             python3 -m unittest discover -s tests   (needs only ffmpeg)
notebooks/         colab.ipynb (Colab launcher)
scripts/           notebook generators (python3 scripts/build_colab.py)
```

## Ethics
Only clone your own voice or voices whose owners have explicitly agreed. Label published content as AI-generated.
Voice recordings are personal data: they are git-ignored and never belong in this repo.

## License
MIT. See [LICENSE](LICENSE). VoxCPM2 model weights are licensed separately by OpenBMB (Apache-2.0).
