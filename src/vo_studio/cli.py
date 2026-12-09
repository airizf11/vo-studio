"""Command line entry point: `vo-studio --data <folder>`."""
from __future__ import annotations

import argparse

from . import __version__


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="vo-studio", description="VO Studio web app (VoxCPM2).")
    p.add_argument("--data", required=True, help="data folder containing voices/ and output/")
    p.add_argument("--default-voice", default=None, help="voice listed first in the UI")
    p.add_argument("--model", default=None, help="model id (default: openbmb/VoxCPM2)")
    p.add_argument("--share", action="store_true", help="create a public gradio.live link (needed on Colab)")
    p.add_argument("--lazy", action="store_true",
                   help="load the model only on the first Generate (default: load in the background at startup)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=7860)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args(argv)

    from .app import build_app
    from .engine import DEFAULT_MODEL, VoxCPMSynthesizer
    from .studio import LazySynthesizer, Studio

    # The UI starts right away; the model loads in the background (or on first Generate with --lazy).
    synth = LazySynthesizer(lambda: VoxCPMSynthesizer(args.model or DEFAULT_MODEL))
    studio = Studio(args.data, synth, default_voice=args.default_voice)
    for voice, refs in studio.library.voices.items():
        print(f"🎤 {voice}: {', '.join(refs)}")
    if not studio.library.voices:
        print(f"No voices yet. Add <data>/voices/<name>/<expression>.wav + .txt, or use the Suara tab.")
    if not args.lazy:
        synth.start_background()
    build_app(studio).queue().launch(share=args.share, server_name=args.host, server_port=args.port,
                                     allowed_paths=[str(studio.data_dir)])


if __name__ == "__main__":
    main()
