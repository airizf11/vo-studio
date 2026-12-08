"""VoxCPM2 backend. Heavy imports (torch, voxcpm) happen only when a model is loaded."""
from __future__ import annotations

from pathlib import Path

DEFAULT_MODEL = "openbmb/VoxCPM2"


def _patch_dtype_for_old_gpus() -> None:
    """GPUs below compute capability 8.0 (e.g. Colab T4) lack full bfloat16 → force float32 there."""
    import torch
    import voxcpm.model.voxcpm2 as m2

    original = m2.pick_runtime_dtype

    def pick(device, dtype):
        if str(device).startswith("cuda") and torch.cuda.get_device_capability()[0] < 8:
            return "float32"
        return original(device, dtype)

    m2.pick_runtime_dtype = pick


class VoxCPMSynthesizer:
    """Callable matching `studio.Synthesizer`, using 'ultimate cloning' (reference + exact transcript)."""

    def __init__(self, model_id: str = DEFAULT_MODEL, cfg_value: float = 2.0):
        import torch
        from voxcpm import VoxCPM

        if torch.cuda.is_available():
            _patch_dtype_for_old_gpus()
        self.model = VoxCPM.from_pretrained(model_id, load_denoiser=False, optimize=False)
        self.sample_rate = self.model.tts_model.sample_rate
        self.cfg_value = cfg_value

    def __call__(self, text: str, reference_wav: Path, transcript: str, steps: int, out_wav: Path) -> None:
        import soundfile as sf

        wav = self.model.generate(text=text, reference_wav_path=str(reference_wav), prompt_wav_path=str(reference_wav),
                                  prompt_text=transcript, cfg_value=self.cfg_value, inference_timesteps=int(steps))
        sf.write(str(out_wav), wav, self.sample_rate)

    def design(self, description: str, text: str, steps: int, out_wav: Path) -> None:
        """Voice design: VoxCPM2 reads a leading '(description)' as the voice to create."""
        import soundfile as sf

        description = description.replace("(", " ").replace(")", " ").strip()
        wav = self.model.generate(text=f"({description}){text}", cfg_value=self.cfg_value,
                                  inference_timesteps=int(steps))
        sf.write(str(out_wav), wav, self.sample_rate)
