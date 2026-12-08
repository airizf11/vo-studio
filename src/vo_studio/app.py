"""Gradio web UI (labels in Indonesian)."""
from __future__ import annotations

import gradio as gr

from .studio import Studio

NEW_VOICE = "(suara baru)"
SCRIPT_HELP = (
    "`@Tokoh = suara` · `[Tokoh/ekspresi] kalimat` · `[ekspresi] kalimat` · baris tanpa tag ikut sebelumnya.\n"
    "```\n@Nara = dinda\n@Raka = riziyan\n[Nara/sedih] Aku nggak nyangka kamu tega.\n[Raka/marah] Kamu yang mulai duluan!\n```"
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

    def on_single(voice, expression, text, takes, steps):
        if not voice or not expression or not (text or "").strip():
            raise gr.Error("Pilih suara, ekspresi, dan isi kalimat.")
        outs = [str(p) for p in studio.synthesize_single(voice, expression, text, int(takes), int(steps))]
        return [outs[i] if i < len(outs) else None for i in range(3)]

    def on_script(script, default_voice, takes, steps, progress=gr.Progress()):
        try:
            res = studio.run_script(script or "", default_voice, int(takes), int(steps),
                                    track=lambda it: progress.tqdm(list(it), desc="Generate"))
        except ValueError as e:
            raise gr.Error(str(e))
        files = [str(f) for f in res.files]
        return str(res.archive), gr.Dropdown(choices=files, value=files[0]), files[0], "\n".join(res.log)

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

    names = studio.voice_names()
    first = names[0] if names else None
    first_exprs = studio.expressions(first)

    with gr.Blocks(title="VO Studio") as app:
        gr.Markdown("## 🎙️ VO Studio")
        with gr.Row():
            steps = gr.Slider(10, 30, value=20, step=2, label="Ketelitian (10 cepat · 20 standar · 30 teliti)")
            refresh_btn = gr.Button("🔄 Muat ulang", scale=0)
        with gr.Tab("Satu kalimat"):
            with gr.Row():
                voice1 = gr.Dropdown(names, value=first, label="Suara")
                expr1 = gr.Dropdown(first_exprs, value=first_exprs[0] if first_exprs else None, label="Ekspresi")
            text1 = gr.Textbox(label="Kalimat", lines=3)
            takes1 = gr.Slider(1, 3, value=2, step=1, label="Jumlah versi (gacha)")
            go1 = gr.Button("Generate", variant="primary")
            with gr.Row():
                out_a, out_b, out_c = gr.Audio(label="v1"), gr.Audio(label="v2"), gr.Audio(label="v3")
            voice1.change(expr_dropdown, voice1, expr1)
            go1.click(on_single, [voice1, expr1, text1, takes1, steps], [out_a, out_b, out_c])
        with gr.Tab("Naskah"):
            gr.Markdown(SCRIPT_HELP)
            script = gr.Textbox(label="Naskah", lines=12)
            with gr.Row():
                default_voice = gr.Dropdown(names, value=first, label="Suara default (sebelum ada tag)")
                takes2 = gr.Slider(1, 3, value=2, step=1, label="Versi per baris")
            go2 = gr.Button("Generate naskah", variant="primary")
            log = gr.Textbox(label="Daftar", lines=8)
            archive = gr.File(label="Download semua (zip)")
            pick = gr.Dropdown(label="Dengarkan file…", choices=[])
            preview = gr.Audio(label="Pratinjau")
            go2.click(on_script, [script, default_voice, takes2, steps], [archive, pick, preview, log])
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
        refresh_btn.click(on_refresh, None, [voice1, expr1, default_voice, voice_add, table])
    return app
