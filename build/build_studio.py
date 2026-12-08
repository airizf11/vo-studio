"""Generate notebooks/studio.ipynb: the VO Studio Gradio app for Colab."""
from nbkit import DRIVE_ROOT, ROOT, code, md, write_notebook

INTRO = """
# 🎙️ VO Studio (VoxCPM2)
**Cara buka:** `Runtime → Change runtime type → T4 GPU` → `Runtime → Run all` → tunggu ±5 menit →
klik link **`https://….gradio.live`** di sel terakhir (bisa dibuka di HP).

**Struktur Drive** (`MyDrive/claude/vo-studio/`):
```
vo-studio/
├── studio.ipynb          ← notebook ini
├── voices/<nama>/        ← <ekspresi>.wav + <ekspresi>.txt (transkrip persis)
├── output/<tanggal>/     ← hasil: single/ dan script-<jam>/
└── tools/                ← notebook sekali pakai (migrasi)
```
Ekspresi = pasangan `.wav` + `.txt` dengan nama sama. `.txt` tanpa `.wav` = slot yang belum direkam.

**Format naskah:**
```
@Nara = dinda
@Raka = riziyan
[Nara/sedih] Aku nggak nyangka kamu tega.
[Raka/marah] Kamu yang mulai duluan!
Baris tanpa tag ikut baris sebelumnya.
[hangat] Ekspresi saja = tokoh terakhir.
```
⚠️ Hanya klon suara sendiri atau orang yang sudah setuju. Tandai konten sebagai buatan AI.
"""

SETUP = f"""
# Cell 2 — GPU, Drive, paths
import datetime, glob, os, re, subprocess, zipfile
from dataclasses import dataclass
import soundfile as sf
import torch

assert torch.cuda.is_available(), 'GPU belum aktif: Runtime → Change runtime type → T4 GPU, lalu Run all lagi.'
from google.colab import drive
drive.mount('/content/drive')

ROOT = '{DRIVE_ROOT}'
VOICES_DIR = os.path.join(ROOT, 'voices')
OUTPUT_DIR = os.path.join(ROOT, 'output')
CACHE_DIR = '/content/ref_cache'
for d in (VOICES_DIR, OUTPUT_DIR, CACHE_DIR):
    os.makedirs(d, exist_ok=True)

DEFAULT_VOICE = 'riziyan'
FALLBACK_EXPRESSIONS = ('netral', 'hangat', 'datar')
AUDIO_EXT = ('wav', 'm4a', 'mp3', 'aac', 'flac', 'ogg')
"""

MODEL = """
# Cell 3 — load VoxCPM2 (T4 has no full bfloat16 → force float32)
import voxcpm.model.voxcpm2 as m2
_pick_dtype = m2.pick_runtime_dtype
m2.pick_runtime_dtype = lambda d, t: ('float32' if str(d).startswith('cuda') and torch.cuda.get_device_capability()[0] < 8
                                      else _pick_dtype(d, t))
from voxcpm import VoxCPM
model = VoxCPM.from_pretrained('openbmb/VoxCPM2', load_denoiser=False, optimize=False)
SAMPLE_RATE = model.tts_model.sample_rate
print('Model siap')
"""

ENGINE = r'''
# Cell 4 — engine
@dataclass
class Reference:
    wav: str          # cached mono 48 kHz copy
    transcript: str
    source: str       # path relative to ROOT


def slugify(text, limit=None):
    s = re.sub(r'[^a-z0-9]+', '-', (text or '').strip().lower()).strip('-')
    return s[:limit].strip('-') if limit else s


def scan_voices():
    """Return ({voice: {expression: Reference}}, missing_txt, pending_slots)."""
    voices, missing_txt, pending = {}, [], []
    for vdir in sorted(glob.glob(os.path.join(VOICES_DIR, '*'))):
        if not os.path.isdir(vdir):
            continue
        voice = slugify(os.path.basename(vdir))
        refs = {}
        for path in sorted(glob.glob(os.path.join(vdir, '*'))):
            stem, ext = os.path.splitext(os.path.basename(path))
            ext = ext.lower().lstrip('.')
            if ext == 'txt':
                if not any(os.path.exists(os.path.join(vdir, f'{stem}.{e}')) for e in AUDIO_EXT):
                    pending.append(f'{voice}/{stem}')
                continue
            if ext not in AUDIO_EXT:
                continue
            txt = os.path.join(vdir, f'{stem}.txt')
            if not os.path.exists(txt):
                missing_txt.append(f'{voice}/{os.path.basename(path)}')
                continue
            cached = os.path.join(CACHE_DIR, f'{voice}__{stem}.wav')
            if not os.path.exists(cached) or os.path.getmtime(cached) < os.path.getmtime(path):
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-ac', '1', '-ar', '48000', cached], check=True)
            refs[slugify(stem)] = Reference(cached, open(txt, encoding='utf-8').read().strip(), os.path.relpath(path, ROOT))
        if refs:
            voices[voice] = refs
    return voices, missing_txt, pending


def resolve_expression(voice, expression):
    """Return (expression_to_use, warning)."""
    available = VOICES[voice]
    if expression in available:
        return expression, ''
    for fallback in FALLBACK_EXPRESSIONS + tuple(available):
        if fallback in available:
            return fallback, (f'{voice} tidak punya "{expression}" → pakai "{fallback}"' if expression else '')


def postprocess(src, dst):
    """Trim leading silence and normalise loudness to -16 LUFS (no hard limiting)."""
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-af',
                    'silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,loudnorm=I=-16:TP=-1.5',
                    '-ar', '48000', dst], check=True)


def synthesize(voice, expression, text, takes, steps, out_dir, prefix='', label=None):
    ref = VOICES[voice][expression]
    os.makedirs(out_dir, exist_ok=True)
    name = f'{prefix}{slugify(label or voice)}-{expression}_{slugify(text, 28) or "vo"}'
    outputs = []
    for take in range(1, int(takes) + 1):
        wav = model.generate(text=text, reference_wav_path=ref.wav, prompt_wav_path=ref.wav,
                             prompt_text=ref.transcript, cfg_value=2.0, inference_timesteps=int(steps))
        raw = '/content/_raw.wav'
        sf.write(raw, wav, SAMPLE_RATE)
        out = os.path.join(out_dir, f'{name}_v{take}.wav')
        postprocess(raw, out)
        outputs.append(out)
    return outputs


def parse_script(script, default_voice, known_voices):
    """Parse a script into [(character, voice, expression|None, text)].

    `@Character = voice` casts a character; `[Character/expression]`, `[Character]` or `[expression]`
    prefix a line; untagged lines inherit the previous speaker and expression.
    """
    cast, lines = {}, []
    character, voice, expression = default_voice, default_voice, None
    for raw in script.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = re.match(r'^@\s*([^=]+?)\s*=\s*(\S+)\s*$', line)
        if m:
            cast[slugify(m.group(1))] = slugify(m.group(2))
            continue
        m = re.match(r'^\[([^\]]+)\]\s*(.*)$', line)
        if m:
            tag, line = m.group(1), m.group(2).strip()
            if '/' in tag:
                who, expr = tag.split('/', 1)
                character, expression = who.strip(), slugify(expr)
                voice = cast.get(slugify(who), slugify(who))
            elif slugify(tag) in cast or slugify(tag) in known_voices:
                character, voice, expression = tag.strip(), cast.get(slugify(tag), slugify(tag)), None
            else:
                expression = slugify(tag)
            if not line:
                continue
        lines.append((character, voice, expression, line))
    return lines


def today_dir():
    return os.path.join(OUTPUT_DIR, datetime.date.today().isoformat())


VOICES, MISSING_TXT, PENDING = scan_voices()
for v, refs in VOICES.items():
    print(f'🎤 {v}: {", ".join(refs)}')
if MISSING_TXT: print('⚠️ Audio tanpa transkrip (.txt):', MISSING_TXT)
if PENDING: print('⏳ Belum direkam:', PENDING)
if not VOICES: print('Belum ada suara. Sudah jalankan tools/migrate-drive.ipynb?')
'''

APP = r'''
# Cell 5 — web app
import gradio as gr


def voice_names():
    names = list(VOICES)
    return sorted(names, key=lambda n: (n != DEFAULT_VOICE, n))


def voices_table():
    t = '| suara | ekspresi |\n|---|---|\n' + ''.join(f'| **{v}** | {", ".join(r)} |\n' for v, r in VOICES.items())
    if MISSING_TXT: t += f'\n⚠️ Audio tanpa transkrip: {", ".join(MISSING_TXT)}'
    if PENDING: t += f'\n\n⏳ Belum direkam: {", ".join(PENDING)}'
    return t


def expression_dropdown(voice):
    exprs = list(VOICES.get(voice, {}))
    return gr.Dropdown(choices=exprs, value=exprs[0] if exprs else None)


def on_refresh():
    global VOICES, MISSING_TXT, PENDING
    VOICES, MISSING_TXT, PENDING = scan_voices()
    names = voice_names(); first = names[0] if names else None
    return (gr.Dropdown(choices=names, value=first), expression_dropdown(first),
            gr.Dropdown(choices=names, value=first), gr.Dropdown(choices=names + ['(suara baru)'], value=first),
            voices_table())


def on_single(voice, expression, text, takes, steps):
    if not voice or not expression or not (text or '').strip():
        raise gr.Error('Pilih suara, ekspresi, dan isi kalimat.')
    stamp = datetime.datetime.now().strftime('%H%M%S_')
    outs = synthesize(voice, expression, text.strip(), takes, steps, os.path.join(today_dir(), 'single'), prefix=stamp)
    return [outs[i] if i < len(outs) else None for i in range(3)]


def on_script(script, default_voice, takes, steps, progress=gr.Progress()):
    lines = parse_script(script, default_voice, set(VOICES))
    if not lines:
        raise gr.Error('Naskah kosong.')
    unknown = sorted({v for _, v, _, _ in lines if v not in VOICES})
    if unknown:
        raise gr.Error(f'Suara tidak ditemukan: {unknown}. Yang ada: {voice_names()}. Cek baris @Tokoh = suara.')
    run_dir = os.path.join(today_dir(), datetime.datetime.now().strftime('script-%H%M'))
    os.makedirs(run_dir, exist_ok=True)
    open(os.path.join(run_dir, 'script.txt'), 'w', encoding='utf-8').write(script)
    files, log = [], []
    for i, (character, voice, expr, text) in enumerate(progress.tqdm(lines, desc='Generate')):
        used, warning = resolve_expression(voice, expr)
        files += synthesize(voice, used, text, takes, steps, run_dir, prefix=f'{i + 1:03d}_', label=character)
        log.append(f'{i + 1:03d} {character} ({voice}/{used}) {text}' + (f'   ⚠️ {warning}' if warning else ''))
    archive = os.path.join(run_dir, 'all-takes.zip')
    with zipfile.ZipFile(archive, 'w') as zf:
        for f in files:
            zf.write(f, os.path.basename(f))
    return archive, gr.Dropdown(choices=files, value=files[0]), files[0], '\n'.join(log)


def on_add(voice_choice, new_voice, expression, audio, transcript, consent):
    voice = slugify(new_voice) if voice_choice == '(suara baru)' else voice_choice
    expression = slugify(expression)
    if not voice or not expression or not audio or not (transcript or '').strip():
        raise gr.Error('Isi nama suara, nama ekspresi, rekaman, dan transkrip persis.')
    if not consent:
        raise gr.Error('Centang persetujuan dulu: hanya suara sendiri atau orang yang sudah setuju.')
    vdir = os.path.join(VOICES_DIR, voice)
    os.makedirs(vdir, exist_ok=True)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', audio, '-ac', '1', os.path.join(vdir, f'{expression}.wav')], check=True)
    open(os.path.join(vdir, f'{expression}.txt'), 'w', encoding='utf-8').write(transcript.strip())
    return f'✅ `voices/{voice}/{expression}` tersimpan. Klik 🔄 Muat ulang.'


names = voice_names(); first = names[0] if names else None
first_exprs = list(VOICES.get(first, {}))
with gr.Blocks(title='VO Studio') as app:
    gr.Markdown('## 🎙️ VO Studio')
    with gr.Row():
        steps = gr.Slider(10, 30, value=20, step=2, label='Ketelitian (10 cepat · 20 standar · 30 teliti)')
        refresh_btn = gr.Button('🔄 Muat ulang', scale=0)
    with gr.Tab('Satu kalimat'):
        with gr.Row():
            voice1 = gr.Dropdown(names, value=first, label='Suara')
            expr1 = gr.Dropdown(first_exprs, value=first_exprs[0] if first_exprs else None, label='Ekspresi')
        text1 = gr.Textbox(label='Kalimat', lines=3)
        takes1 = gr.Slider(1, 3, value=2, step=1, label='Jumlah versi (gacha)')
        go1 = gr.Button('Generate', variant='primary')
        with gr.Row():
            out_a, out_b, out_c = gr.Audio(label='v1'), gr.Audio(label='v2'), gr.Audio(label='v3')
        voice1.change(expression_dropdown, voice1, expr1)
        go1.click(on_single, [voice1, expr1, text1, takes1, steps], [out_a, out_b, out_c])
    with gr.Tab('Naskah'):
        gr.Markdown('`@Tokoh = suara` · `[Tokoh/ekspresi] kalimat` · `[ekspresi] kalimat` · baris tanpa tag ikut sebelumnya.\n'
                    '```\n@Nara = dinda\n@Raka = riziyan\n[Nara/sedih] Aku nggak nyangka kamu tega.\n[Raka/marah] Kamu yang mulai duluan!\n```')
        script = gr.Textbox(label='Naskah', lines=12)
        with gr.Row():
            default_voice = gr.Dropdown(names, value=first, label='Suara default (sebelum ada tag)')
            takes2 = gr.Slider(1, 3, value=2, step=1, label='Versi per baris')
        go2 = gr.Button('Generate naskah', variant='primary')
        log = gr.Textbox(label='Daftar', lines=8)
        archive = gr.File(label='Download semua (zip)')
        pick = gr.Dropdown(label='Dengarkan file…', choices=[])
        preview = gr.Audio(label='Pratinjau')
        go2.click(on_script, [script, default_voice, takes2, steps], [archive, pick, preview, log])
        pick.change(lambda f: f, pick, preview)
    with gr.Tab('Suara'):
        table = gr.Markdown(voices_table())
        gr.Markdown('### ➕ Tambah suara / ekspresi\nRekam 12–18 dtk, satu emosi dari awal sampai akhir, ketik transkrip **persis**.')
        with gr.Row():
            voice_add = gr.Dropdown(names + ['(suara baru)'], value=first, label='Suara')
            new_voice = gr.Textbox(label='Nama suara baru (kalau pilih "suara baru")')
            expr_add = gr.Textbox(label='Nama ekspresi (mis. netral, sedih)')
        audio_add = gr.Audio(label='Rekaman (upload atau rekam langsung)', type='filepath', sources=['upload', 'microphone'])
        transcript_add = gr.Textbox(label='Transkrip persis', lines=3)
        consent = gr.Checkbox(label='Ini suaraku sendiri, atau pemilik suara sudah setuju suaranya diklon.')
        status = gr.Markdown()
        gr.Button('Simpan ke Drive').click(on_add, [voice_add, new_voice, expr_add, audio_add, transcript_add, consent], [status])
    refresh_btn.click(on_refresh, None, [voice1, expr1, default_voice, voice_add, table])

app.queue().launch(share=True, debug=True, allowed_paths=['/content'])
'''

FALLBACK = r'''
SCRIPT = """
@Raka = riziyan
[Raka/ceria] Halo semua, balik lagi di channel aku!
[hangat] Hari ini aku mau cerita sesuatu.
"""
TAKES = 2
from IPython.display import Audio, display
run_dir = os.path.join(today_dir(), datetime.datetime.now().strftime('script-%H%M'))
for i, (character, voice, expr, text) in enumerate(parse_script(SCRIPT, DEFAULT_VOICE, set(VOICES))):
    used, warning = resolve_expression(voice, expr)
    print(f'{i + 1:03d} {character} ({voice}/{used}) {text}', '⚠️ ' + warning if warning else '')
    for f in synthesize(voice, used, text, TAKES, 20, run_dir, prefix=f'{i + 1:03d}_', label=character):
        display(Audio(f))
'''

cells = [
    md(INTRO),
    code("# Cell 1 — install\n!pip install -q voxcpm soundfile gradio"),
    code(SETUP), code(MODEL), code(ENGINE), code(APP),
    md("### Kalau web app bermasalah: mode tanpa UI\nHentikan sel di atas (■), isi `SCRIPT`, jalankan."),
    code(FALLBACK),
]

if __name__ == "__main__":
    write_notebook(cells, ROOT / "notebooks" / "studio.ipynb")
