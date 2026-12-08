"""Generate notebooks/tools/migrate-drive.ipynb: one-off move from `MyDrive/Klon Suara` to the vo-studio layout."""
import json

from nbkit import DRIVE_ROOT, ROOT, code, md, write_notebook

data = json.loads((ROOT / "scripts" / "data" / "riziyan-transcripts.json").read_text())

INTRO = """
# 🧹 Migrasi Drive (sekali jalan)
Memindahkan isi `MyDrive/Klon Suara/` ke `MyDrive/claude/vo-studio/`:

| Lama | Baru |
|---|---|
| `Klon Suara/acuan-1.wav` … `acuan-5.wav` | `voices/riziyan/hangat, tegas, datar, lesu, ceria.wav` |
| `Klon Suara/<ekspresi>.wav` (netral, sedih, …) | `voices/riziyan/<ekspresi>.wav` |
| `Klon Suara/suara/<nama>/*` | `voices/<nama>/*` |
| `Klon Suara/hasil/` | `output/legacy/` |
| (transkrip bawaan) | `voices/riziyan/<ekspresi>.txt`, termasuk slot yang belum direkam |

**Langkah:**
1. `Runtime → Run all` dengan `DRY_RUN = True` → hanya **menampilkan rencana**, tidak ada yang dipindah.
2. Cek rencananya. Kalau sudah benar → ubah `DRY_RUN = False` → `Run all` lagi.

File yang tujuannya sudah ada **tidak ditimpa** (dilaporkan). Tidak perlu GPU.
"""

CONFIG = f"""
DRY_RUN = True   # ← ubah ke False untuk benar-benar memindahkan

import os, shutil, glob, json
from google.colab import drive
drive.mount('/content/drive')
OLD = '/content/drive/MyDrive/Klon Suara'
NEW = '{DRIVE_ROOT}'
VOICE = '{data["voice"]}'
LEGACY_ALIAS = {data["legacy_alias"]!r}
TRANSCRIPTS = {json.dumps(data["transcripts"], ensure_ascii=False, indent=4)}
AUDIO_EXT = ('wav', 'm4a', 'mp3', 'aac', 'flac', 'ogg')
assert os.path.isdir(OLD), f'Folder lama tidak ada: {{OLD}}'
"""

PLAN = r"""
moves, writes, skipped = [], [], []

def plan_move(src, dst):
    (skipped if os.path.exists(dst) else moves).append((src, dst))

voice_dir = os.path.join(NEW, 'voices', VOICE)
for path in sorted(glob.glob(os.path.join(OLD, '*'))):
    if not os.path.isfile(path):
        continue
    stem, ext = os.path.splitext(os.path.basename(path))
    if ext.lower().lstrip('.') in AUDIO_EXT + ('txt',):
        plan_move(path, os.path.join(voice_dir, LEGACY_ALIAS.get(stem, stem) + ext.lower()))

for vdir in sorted(glob.glob(os.path.join(OLD, 'suara', '*'))):
    for path in sorted(glob.glob(os.path.join(vdir, '*'))):
        plan_move(path, os.path.join(NEW, 'voices', os.path.basename(vdir).lower(), os.path.basename(path)))

if os.path.isdir(os.path.join(OLD, 'hasil')):
    plan_move(os.path.join(OLD, 'hasil'), os.path.join(NEW, 'output', 'legacy'))

incoming_txt = {os.path.basename(d) for _, d in moves if d.endswith('.txt') and os.path.dirname(d) == voice_dir}
for expr, text in TRANSCRIPTS.items():
    dst = os.path.join(voice_dir, f'{expr}.txt')
    if not os.path.exists(dst) and f'{expr}.txt' not in incoming_txt:
        writes.append((dst, text))

rel = lambda p: p.replace('/content/drive/MyDrive/', '')
print(f'PINDAH ({len(moves)}):'); [print(f'  {rel(s)}  →  {rel(d)}') for s, d in moves]
print(f'\nTULIS TRANSKRIP ({len(writes)}):'); [print(f'  {rel(d)}') for d, _ in writes]
if skipped:
    print(f'\n⚠️ DILEWATI, tujuan sudah ada ({len(skipped)}):'); [print(f'  {rel(s)}  →  {rel(d)}') for s, d in skipped]
"""

RUN = r"""
if DRY_RUN:
    print('DRY_RUN = True → tidak ada yang dipindah. Ubah ke False lalu Run all lagi.')
else:
    for src, dst in moves:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(src, dst)
    for dst, text in writes:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'w', encoding='utf-8').write(text)
    os.makedirs(os.path.join(NEW, 'output'), exist_ok=True)
    # remove now-empty folders in the old tree
    for d, _, _ in sorted(os.walk(OLD), key=lambda x: -len(x[0])):
        if d != OLD and not os.listdir(d):
            os.rmdir(d)
    left = [p for p in glob.glob(os.path.join(OLD, '**', '*'), recursive=True)]
    print(f'✅ Selesai: {len(moves)} dipindah, {len(writes)} transkrip ditulis.')
    print('Sisa di folder lama:', [p.replace(OLD + '/', '') for p in left] or 'kosong')
"""

cells = [md(INTRO), code(CONFIG), code(PLAN), code(RUN)]

if __name__ == "__main__":
    write_notebook(cells, ROOT / "notebooks" / "tools" / "migrate-drive.ipynb", gpu=False)
