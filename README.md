# VO Studio

Voice-over studio built on [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2), running on free Google Colab (T4 GPU).
Clone consenting voices from short reference recordings, one recording per expression, and generate VO lines
or whole multi-character scripts through a Gradio web app.

## Layout

### This repo (local)
```
vo-studio/
├── README.md
├── build/                      # source of truth — notebooks are generated from here
│   ├── nbkit.py                # notebook helpers + Drive root path
│   ├── build_studio.py         # → notebooks/studio.ipynb
│   ├── build_migrate.py        # → notebooks/tools/migrate-drive.ipynb
│   └── data/riziyan-transcripts.json
├── notebooks/
│   ├── studio.ipynb            # the app (generated)
│   ├── tools/migrate-drive.ipynb
│   └── archive/                # superseded experiments (old Drive paths, kept for reference)
└── docs/
    ├── voxcpm2-notes.md        # model facts, lessons learned
    ├── expression-map.md       # which expression is for what + recording scripts
    └── recording-guide-v1.md   # first recording session (acuan-1…5)
```

### Google Drive (runtime data, not in git)
```
MyDrive/claude/vo-studio/
├── studio.ipynb                # open this in Colab → Run all
├── voices/<name>/<expression>.wav + <expression>.txt
├── output/<YYYY-MM-DD>/single/ and script-<HHMM>/
└── tools/migrate-drive.ipynb
```

## Conventions
- **Voice** = folder `voices/<name>/` (lowercase, `-` for spaces).
- **Expression** = `<expression>.wav` + `<expression>.txt` with the *exact* transcript. A `.txt` without audio is a slot not yet recorded.
- Reference clips: 12–18 s, one emotion throughout, same mic setup per voice.
- Script syntax: `@Character = voice`, `[Character/expression] line`, `[expression] line`; untagged lines inherit.
- Audio never goes into git (privacy + size); it lives in Drive.

## Workflow
1. Edit `build/*.py`, then regenerate: `cd build && python3 build_studio.py && python3 build_migrate.py`.
2. Upload the generated notebook to Drive (as a new file; the Drive connector cannot overwrite manual uploads).
3. In Colab: T4 GPU → Run all → open the `gradio.live` link.

## Ethics
Only clone your own voice or voices whose owners have agreed. Label published content as AI-generated.
