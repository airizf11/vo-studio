"""Generate notebooks/colab.ipynb: thin Colab launcher that installs vo-studio from GitHub and runs it on Drive data."""
from nbkit import ROOT, code, md, write_notebook

INTRO = """
# 🎙️ VO Studio on Colab
1. `Runtime → Change runtime type → T4 GPU`
2. Edit the settings cell below if needed (data folder in your Google Drive).
3. `Runtime → Run all` → open the **`https://….gradio.live`** link at the bottom (works on phone too).

Your voices live in **your** Drive: `<DATA_DIR>/voices/<name>/<expression>.wav + .txt`.
Results go to `<DATA_DIR>/output/<date>/`.

⚠️ Only clone your own voice or voices whose owners agreed. Label published content as AI-generated.
"""

SETTINGS_TEMPLATE = """
# Settings
REPO = 'https://github.com/airizf11/vo-studio'       # or your fork
REF = 'main'                                          # branch or tag
DATA_DIR = '{data_dir}'         # data folder in your Drive
DEFAULT_VOICE = '{voice}'                                    # voice shown first in the UI (optional)
"""

INSTALL = """
import subprocess, sys, torch
assert torch.cuda.is_available(), 'No GPU: Runtime → Change runtime type → T4 GPU, then Run all again.'
from google.colab import drive
drive.mount('/content/drive')
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', f'git+{REPO}@{REF}'], check=True)
"""

RUN = """
from vo_studio.cli import main
args = ['--data', DATA_DIR, '--share']
if DEFAULT_VOICE:
    args += ['--default-voice', DEFAULT_VOICE]
main(args)
"""


def build(data_dir: str = "/content/drive/MyDrive/vo-studio", voice: str = "") -> list:
    return [md(INTRO), code(SETTINGS_TEMPLATE.format(data_dir=data_dir, voice=voice)), code(INSTALL), code(RUN)]


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    p = argparse.ArgumentParser(description="Generate the Colab launcher (defaults = public notebook in repo).")
    p.add_argument("--data-dir", default="/content/drive/MyDrive/vo-studio")
    p.add_argument("--voice", default="")
    p.add_argument("--out", type=Path, default=ROOT / "notebooks" / "colab.ipynb")
    a = p.parse_args()
    write_notebook(build(a.data_dir, a.voice), a.out.resolve())
