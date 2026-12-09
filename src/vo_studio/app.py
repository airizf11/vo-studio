"""Gradio web UI (labels in Indonesian)."""
from __future__ import annotations

from pathlib import Path

import gradio as gr

from .studio import Stopped, Studio, parse_picks

GPU = dict(concurrency_id="gpu", concurrency_limit=1)   # one shared queue for everything that uses the model
BUSY_HELP = ("Semua tab/perangkat memakai **satu model & satu antrean**. Kalau tombol terasa \"menunggu\", "
             "berarti ada proses lain yang sedang jalan (cek status di atas). Pakai satu tab saja. "
             "⏹ Stop berhenti setelah take yang sedang jalan selesai.")

NEW_VOICE = "(suara baru)"
DESIGN_TEXT = (
    "Halo, senang bertemu denganmu. Hari ini aku mau bercerita sedikit tentang perjalananku. "
    "Ada banyak hal yang terjadi, ada yang lucu, ada yang sedih, tapi semuanya membuatku belajar."
)
DESIGN_HELP = (
    "Buat suara **fiktif** dari deskripsi, lalu simpan sebagai suara baru untuk tokoh drama.\n"
    "- Deskripsi: usia, gender, warna suara, gaya bicara. Contoh: *an old Indonesian man, hoarse slow voice, warm* · "
    "*a cheerful teenage girl, high-pitched, fast talker* · *a deep calm male narrator*.\n"
    "- Kalimat ±12–18 dtk dan bernada sesuai ekspresi yang mau disimpan. Kalimat ini jadi **transkrip acuan**.\n"
    "- Hasil desain bersifat gacha: buat beberapa versi, simpan yang paling pas.\n"
    "- Jangan mendeskripsikan atau meniru orang nyata tertentu."
)
WORDS_LABEL = "Timestamp per kata (.srt + .json) · pertama kali download model ±1,2 GB"
MIX_HELP = ("Setelah selesai, **v1 tiap baris** otomatis digabung jadi satu audio + `mix.srt` (per baris) + "
            "`mix.json` (timeline untuk editor/AI). Mau pakai versi lain? Isi mis. `3=2, 7=3` (baris 3 pakai v2, "
            "baris 7 pakai v3) lalu **Gabung ulang**. Tidak perlu generate lagi.")
CAPTION_HELP = (
    "Timestamp per kata untuk **audio apa pun yang teksnya kamu tahu**: hasil editan akhir dari CapCut/Audacity, "
    "rekamanmu sendiri, dll. Teks harus **persis** sama dengan yang diucapkan (angka tulis pakai huruf).\n"
    "Hasil: `.captions.srt` (frasa pendek, siap untuk Reels/TikTok) · `.words.srt` (per kata) · `.json`. "
    "Pertama kali dipakai, model timestamp (±1,2 GB) diunduh dulu."
)
SCRIPT_HELP = (
    "`@Tokoh = suara` · `[Tokoh/ekspresi] kalimat` · `[ekspresi] kalimat` · baris tanpa tag ikut sebelumnya.\n"
    "```\n@Sari = dinda\n@Raka = andi\n[Sari/sedih] Aku nggak nyangka kamu tega.\n[Raka/marah] Kamu yang mulai duluan!\n```"
)


def build_app(studio: Studio) -> gr.Blocks:
    def voices_table() -> str:
        lib = studio.library
        t = "| suara | ekspresi |\n|---|---|\n" + "".join(f"| **{v}** | {', '.join(r)} |\n" for v, r in lib.voices.items())
        if lib.missing_transcript:
            t += f"\n⚠️ Audio tanpa transkrip: {', '.join(lib.missing_transcript)}"
        if lib.pending:
            t += f"\n\n⏳ Belum direkam: {', '.join(lib.pending)}"
        return t

    def expr_dropdown(voice):
        exprs = studio.expressions(voice)
        return gr.Dropdown(choices=exprs, value=exprs[0] if exprs else None)

    def on_refresh():
        studio.refresh()
        names = studio.voice_names()
        first = names[0] if names else None
        return (gr.Dropdown(choices=names, value=first), expr_dropdown(first), gr.Dropdown(choices=names, value=first),
                gr.Dropdown(choices=names + [NEW_VOICE], value=first), voices_table())

    def pad3(outs):
        return [outs[i] if i < len(outs) else None for i in range(3)]

    def caption_files(path):
        stem = Path(path).with_suffix("")
        cands = [stem.with_name(stem.name + ".captions.srt"), stem.with_name(stem.name + ".words.srt"),
                 stem.with_suffix(".json")]
        return [str(c) for c in cands if c.exists()]

    def on_single(voice, expression, text, takes, steps, words):
        if not voice or not expression or not (text or "").strip():
            raise gr.Error("Pilih suara, ekspresi, dan isi kalimat.")
        outs, caps = [], []
        try:
            for path in studio.iter_single(voice, expression, text, int(takes), int(steps), bool(words)):
                outs.append(str(path))
                caps += caption_files(path)
                yield pad3(outs) + [caps or None]
        except Stopped:
            gr.Warning(f"Dihentikan. {len(outs)} versi sempat jadi.")
            yield pad3(outs) + [caps or None]

    def mix_outputs(mix):
        if mix is None:
            return None, None
        return str(mix.wav), [str(f) for f in mix.files() if f != mix.wav]

    def on_script(script, default_voice, takes, steps, gap_ms, words):
        try:
            for state, res in studio.iter_script(script or "", default_voice, int(takes), int(steps), int(gap_ms),
                                                 bool(words)):
                files = [str(f) for f in res.files]
                latest = files[-1] if files else None
                done = state != "take"
                if state == "stopped":
                    gr.Warning(f"Dihentikan. {len(files)} file sempat jadi (ada di zip).")
                mix_wav, mix_files = mix_outputs(res.mix) if done else (None, None)
                yield (str(res.archive) if done else None, gr.Dropdown(choices=files, value=latest), latest,
                       "\n".join(res.log), mix_wav, mix_files, str(res.run_dir))
        except ValueError as e:
            raise gr.Error(str(e))

    def on_remix(run_dir, picks, gap_ms, words):
        if not run_dir:
            raise gr.Error("Generate naskah dulu.")
        try:
            mix = studio.remix(run_dir, parse_picks(picks), int(gap_ms), bool(words))
        except ValueError as e:
            raise gr.Error(str(e))
        return mix_outputs(mix)

    def on_add(voice_choice, new_voice, expression, audio_file, transcript, consent):
        voice = new_voice if voice_choice == NEW_VOICE else voice_choice
        if not consent:
            raise gr.Error("Centang persetujuan dulu: hanya suara sendiri atau orang yang sudah setuju.")
        if not audio_file:
            raise gr.Error("Rekaman belum ada.")
        try:
            vdir = studio.add_reference(voice or "", expression or "", audio_file, transcript or "")
        except ValueError:
            raise gr.Error("Isi nama suara, nama ekspresi, dan transkrip persis.")
        return f"✅ `{vdir.relative_to(studio.data_dir)}` tersimpan. Klik 🔄 Muat ulang."

    def on_design(description, text, takes, steps):
        outs = []

        def update():
            choices = [f"v{i}" for i in range(1, len(outs) + 1)] or ["v1"]
            return pad3(outs) + [list(outs), gr.Radio(choices=choices, value=choices[0])]
        try:
            for path in studio.iter_design(description or "", text or "", int(takes), int(steps)):
                outs.append(str(path))
                yield update()
        except ValueError as e:
            raise gr.Error(str(e))
        except Stopped:
            gr.Warning(f"Dihentikan. {len(outs)} versi sempat jadi.")
            yield update()

    def on_caption(audio_file, text):
        try:
            files = studio.caption_audio(audio_file, text or "")
        except ValueError as e:
            raise gr.Error(str(e))
        preview = next((f for f in files if f.name.endswith(".captions.srt")), None)
        return [str(f) for f in files[1:]], preview.read_text(encoding="utf-8") if preview else ""

    def on_stop():
        studio.request_stop()

    def on_tick():
        return studio.status_text(), "\n".join(list(studio.log_lines)[-15:])

    def on_save_design(takes, pick, voice, expression, description, text):
        if not takes:
            raise gr.Error("Generate dulu, lalu pilih versi yang mau disimpan.")
        if not (voice or "").strip():
            raise gr.Error("Isi nama suara baru (mis. kakek, sari).")
        take = takes[int((pick or "v1").lstrip("v")) - 1]
        vdir = studio.save_design(take, voice, expression or "netral", description or "", text or "")
        return f"✅ `{vdir.relative_to(studio.data_dir)}` tersimpan. Klik 🔄 Muat ulang, lalu pakai di naskah."

    names = studio.voice_names()
    first = names[0] if names else None
    first_exprs = studio.expressions(first)

    with gr.Blocks(title="VO Studio") as app:
        gr.Markdown("## 🎙️ VO Studio")
        with gr.Row():
            status_md = gr.Markdown(studio.status_text())
            stop_btn = gr.Button("⏹ Stop", variant="stop", scale=0)
        with gr.Accordion("📜 Log proses", open=False):
            log_box = gr.Textbox(show_label=False, lines=10, max_lines=15, interactive=False)
            gr.Markdown(BUSY_HELP)
        with gr.Row():
            steps = gr.Slider(10, 30, value=20, step=2, label="Ketelitian (10 cepat · 20 standar · 30 teliti)")
            refresh_btn = gr.Button("🔄 Muat ulang", scale=0)
        with gr.Tab("Satu kalimat"):
            with gr.Row():
                voice1 = gr.Dropdown(names, value=first, label="Suara")
                expr1 = gr.Dropdown(first_exprs, value=first_exprs[0] if first_exprs else None, label="Ekspresi")
            text1 = gr.Textbox(label="Kalimat", lines=3)
            with gr.Row():
                takes1 = gr.Slider(1, 3, value=2, step=1, label="Jumlah versi (gacha)")
                words1 = gr.Checkbox(label=WORDS_LABEL)
            go1 = gr.Button("Generate", variant="primary")
            with gr.Row():
                out_a, out_b, out_c = gr.Audio(label="v1"), gr.Audio(label="v2"), gr.Audio(label="v3")
            caps1 = gr.Files(label="Caption: .captions.srt (frasa pendek) · .words.srt (per kata) · .json")
            voice1.change(expr_dropdown, voice1, expr1)
            ev_single = go1.click(on_single, [voice1, expr1, text1, takes1, steps, words1],
                                  [out_a, out_b, out_c, caps1], **GPU)
        with gr.Tab("Naskah"):
            gr.Markdown(SCRIPT_HELP)
            script = gr.Textbox(label="Naskah", lines=12)
            with gr.Row():
                default_voice = gr.Dropdown(names, value=first, label="Suara default (sebelum ada tag)")
                takes2 = gr.Slider(1, 3, value=2, step=1, label="Versi per baris")
            with gr.Row():
                gap = gr.Slider(0, 1500, value=300, step=50, label="Jeda antar baris (ms)")
                words2 = gr.Checkbox(label=WORDS_LABEL)
            go2 = gr.Button("Generate naskah", variant="primary")
            log = gr.Textbox(label="Daftar", lines=8)
            archive = gr.File(label="Download semua (zip)")
            pick = gr.Dropdown(label="Dengarkan file…", choices=[])
            preview = gr.Audio(label="Pratinjau")
            gr.Markdown("### 🎬 Hasil gabungan\n" + MIX_HELP)
            mix_audio = gr.Audio(label="Gabungan")
            mix_files = gr.Files(label="SRT / JSON")
            run_dir = gr.State("")
            with gr.Row():
                picks = gr.Textbox(label="Ganti versi per baris", placeholder="3=2, 7=3")
                remix_btn = gr.Button("🎬 Gabung ulang", scale=0)
            ev_script = go2.click(on_script, [script, default_voice, takes2, steps, gap, words2],
                                  [archive, pick, preview, log, mix_audio, mix_files, run_dir], **GPU)
            remix_btn.click(on_remix, [run_dir, picks, gap, words2], [mix_audio, mix_files], **GPU)
            pick.change(lambda f: f, pick, preview)
        with gr.Tab("Suara"):
            table = gr.Markdown(voices_table())
            gr.Markdown("### ➕ Tambah suara / ekspresi\nRekam 12–18 dtk, satu emosi dari awal sampai akhir, "
                        "ketik transkrip **persis**.")
            with gr.Row():
                voice_add = gr.Dropdown(names + [NEW_VOICE], value=first, label="Suara")
                new_voice = gr.Textbox(label=f'Nama suara baru (kalau pilih "{NEW_VOICE}")')
                expr_add = gr.Textbox(label="Nama ekspresi (mis. netral, sedih)")
            audio_add = gr.Audio(label="Rekaman (upload atau rekam langsung)", type="filepath",
                                 sources=["upload", "microphone"])
            transcript_add = gr.Textbox(label="Transkrip persis", lines=3)
            consent = gr.Checkbox(label="Ini suaraku sendiri, atau pemilik suara sudah setuju suaranya diklon.")
            status = gr.Markdown()
            gr.Button("Simpan ke folder data").click(
                on_add, [voice_add, new_voice, expr_add, audio_add, transcript_add, consent], [status])
        gpu_events = [ev_single, ev_script]
        if studio.can_design():
            with gr.Tab("Desain suara"):
                gr.Markdown(DESIGN_HELP)
                description = gr.Textbox(label="Deskripsi suara", lines=2,
                                         placeholder="an old Indonesian man, hoarse slow voice, warm")
                design_text = gr.Textbox(label="Kalimat (jadi transkrip acuan)", lines=3, value=DESIGN_TEXT)
                takes3 = gr.Slider(1, 3, value=3, step=1, label="Jumlah versi")
                go3 = gr.Button("Generate desain", variant="primary")
                with gr.Row():
                    d_a, d_b, d_c = gr.Audio(label="v1"), gr.Audio(label="v2"), gr.Audio(label="v3")
                design_takes = gr.State([])
                gr.Markdown("### 💾 Simpan versi terbaik sebagai suara")
                with gr.Row():
                    design_pick = gr.Radio(["v1"], value="v1", label="Versi")
                    design_voice = gr.Textbox(label="Nama suara (mis. kakek)")
                    design_expr = gr.Textbox(label="Ekspresi", value="netral")
                design_status = gr.Markdown()
                ev_design = go3.click(on_design, [description, design_text, takes3, steps],
                                      [d_a, d_b, d_c, design_takes, design_pick], **GPU)
                gpu_events.append(ev_design)
                gr.Button("Simpan sebagai suara").click(
                    on_save_design, [design_takes, design_pick, design_voice, design_expr, description, design_text],
                    [design_status])
        with gr.Tab("Caption"):
            gr.Markdown(CAPTION_HELP)
            cap_audio = gr.Audio(label="Audio", type="filepath", sources=["upload"])
            cap_text = gr.Textbox(label="Teks persis", lines=6)
            cap_btn = gr.Button("Buat timestamp", variant="primary")
            cap_files = gr.Files(label="Hasil")
            cap_preview = gr.Textbox(label="Pratinjau .captions.srt", lines=10)
            cap_btn.click(on_caption, [cap_audio, cap_text], [cap_files, cap_preview], **GPU)
        refresh_btn.click(on_refresh, None, [voice1, expr1, default_voice, voice_add, table])
        # Stop: flag the running job (any tab) and cancel this tab's pending/running events.
        stop_btn.click(on_stop, None, None, cancels=gpu_events, queue=False)
        # Status/log refresh bypasses the queue so it keeps updating while the GPU is busy.
        gr.Timer(1.5).tick(on_tick, None, [status_md, log_box], queue=False, show_progress="hidden")
    return app
