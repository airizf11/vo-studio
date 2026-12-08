# Klon suara sendiri dengan VoxCPM2 + Google Colab — catatan bekal sesi baru

> Dibuat 2026-12-08 dari pengalaman proyek "Nara" (VO drama vertikal). Tempel/lampirkan file ini di awal sesi AI baru.
> Isinya: tujuan, kondisi pemilik, fakta yang sudah teruji, resep teknis yang sudah jalan, dan hal yang belum pasti.

---

## 1. Tujuan
Mengklon **suara saya sendiri** (riziyan) supaya bisa dipakai untuk narasi/VO, memakai **VoxCPM2** yang dijalankan di **Google Colab gratis**.

## 2. Tentang saya (untuk AI)
- Mac saya RAM **8 GB** (terlalu lambat untuk VoxCPM2, lihat bagian 4).
- Punya akun Google (Drive + Colab). AI boleh membuat notebook dan mengunggahnya ke Google Drive saya lewat konektor Drive; saya cukup klik **Runtime → Run all**.

## 3. Fakta VoxCPM2 (sudah dicek)
- Model TTS dari OpenBMB, lisensi **Apache-2.0** (boleh komersial), ±2 miliar parameter, **mendukung bahasa Indonesia**, keluaran **48 kHz**.
- Tiga cara pakai:
  1. **Desain suara**: suara dibuat dari deskripsi teks, format `"(deskripsi)kalimat"`. Contoh: `"(a cute 15-year-old Indonesian girl, high-pitched sweet voice)Halo semua!"`
  2. **Klon terkendali**: rekaman acuan + instruksi gaya.
  3. **Klon paling mirip ("ultimate cloning")**: rekaman acuan **+ transkripnya yang persis**. Untuk kemiripan maksimal, berikan klip yang sama ke `reference_wav_path` **dan** `prompt_wav_path`, ditambah `prompt_text` = transkrip klip itu.
- Bisa **fine-tuning LoRA / SFT** dengan data **±5–10 menit** suara (menurut model card resmi). Skrip: `scripts/train_voxcpm_finetune.py` + config `voxcpm_finetune_lora.yaml`. Panduan lengkapnya ada di "Fine-tuning Guide" di dokumentasi VoxCPM (ReadTheDocs). **Belum pernah saya coba.**

## 4. Pelajaran dari proyek sebelumnya (jangan diulang)
| Percobaan | Hasil |
|---|---|
| Mac 8 GB, GPU (MPS) float32 | **Kehabisan memori** (butuh ±9 GB) |
| Mac 8 GB, GPU (MPS) bfloat16 | Jalan, tapi **±24 menit untuk 3,8 detik suara** |
| Mac 8 GB, CPU bfloat16 | Jalan, **±10 menit untuk 2,6 detik suara** |
| **Google Colab gratis, GPU T4** | **Cepat**: puluhan kalimat dalam beberapa menit ✅ |

Pelajaran lain:
- **Hasilnya seperti gacha**: kalimat yang sama bisa bagus atau meleset tiap kali dibuat. Selalu buat **2–3 versi per kalimat**, lalu saya pilih.
- **Menambah deskripsi emosi** (mis. "sad, soft") pada mode klon justru membuat suara **kurang mirip / kurang natural**. Versi **tanpa deskripsi** lebih bagus.
- Dengarkan rekaman acuan baik-baik sebelum dipakai: di proyek sebelumnya saya sempat salah menilai acuan, sehingga semua hasil ikut meleset.
- Hasil sering punya **hening di awal sampai ±1 detik**. Rapikan dengan ffmpeg (`silenceremove`), lalu samakan kenyaringan ke **-16 LUFS** (`loudnorm=I=-16:TP=-1.5`).
- Jangan "mastering" pakai limiter keras: hasilnya terdengar aneh.
- Konektor Google Drive **tidak bisa mengubah isi file** yang sudah ada → tiap versi notebook diunggah sebagai **file baru**.

## 5. Yang saya perlu siapkan
1. **Rekaman suara saya** (lihat bagian 6).
2. **Transkrip persis** tiap rekaman (kata per kata, termasuk "eh", "ya", dsb. kalau terucap).
3. Folder di Google Drive, mis. `Klon Suara/`, berisi rekaman (`.wav` kalau bisa).
4. Kalimat-kalimat yang ingin diucapkan dengan suara klon.

## 6. Berapa lama rekaman yang dibutuhkan?
Jujur: **tidak ada klon yang dijamin "sempurna"**. Dokumentasi resmi tidak menyebut durasi minimal/maksimal klip acuan, hanya "klip pendek". Panduan praktis:

| Tujuan | Rekaman | Catatan |
|---|---|---|
| **Klon cepat (tanpa training)** | Klip acuan **±10–20 detik**, satu tarikan, jelas | Siapkan **3–5 klip** dengan nada berbeda (biasa, ceria, pelan), lalu uji mana yang hasilnya paling mirip. Klip terlalu panjang memperlambat dan belum tentu lebih mirip |
| **Klon paling mirip (fine-tuning LoRA)** | **±5–10 menit total** (resmi), dipotong per kalimat ±3–15 detik, masing-masing dengan transkrip | Butuh langkah training; perlu dicek apakah muat di GPU T4 gratis atau perlu Colab berbayar |

Cara merekam:
- Ruangan **sunyi**, tanpa musik/kipas/AC berisik; ruangan kecil berisi kain (kamar dengan kasur/lemari) lebih baik daripada ruangan kosong yang bergema.
- HP/mikrofon **±15–20 cm** dari mulut, posisi sama terus.
- Bicara **natural** seperti gaya yang nanti dipakai (kalau untuk narasi, rekam gaya narasi).
- Jangan pakai filter/efek aplikasi perekam. Simpan kualitas terbaik (WAV, atau kualitas tertinggi aplikasi).

## 7. Resep notebook Colab yang sudah terbukti jalan (GPU T4)
```python
# Sel 1
!pip install -q voxcpm soundfile

# Sel 2 — cek GPU & sambungkan Drive
import torch, os
assert torch.cuda.is_available(), 'GPU belum aktif: Runtime → Change runtime type → T4 GPU, lalu Run all lagi.'
from google.colab import drive
drive.mount('/content/drive')
FOLDER = '/content/drive/MyDrive/Klon Suara'
HASIL = os.path.join(FOLDER, 'hasil'); os.makedirs(HASIL, exist_ok=True)

# Sel 3 — muat model. T4 tidak mendukung bfloat16 penuh → paksa float32
import voxcpm.model.voxcpm2 as m2
_asli = m2.pick_runtime_dtype
m2.pick_runtime_dtype = lambda d, t: 'float32' if str(d).startswith('cuda') and torch.cuda.get_device_capability()[0] < 8 else _asli(d, t)
from voxcpm import VoxCPM
import soundfile as sf
model = VoxCPM.from_pretrained('openbmb/VoxCPM2', load_denoiser=False, optimize=False)
SR = model.tts_model.sample_rate  # 48000

# Sel 4 — klon paling mirip: acuan sebagai referensi + awalan bertranskrip, 2 versi per kalimat
ACUAN = os.path.join(FOLDER, 'acuan-1.wav')
ACUAN_TEKS = 'transkrip persis acuan-1.wav di sini'
KALIMAT = [('k01', 'Kalimat pertama.'), ('k02', 'Kalimat kedua.')]
for kode, teks in KALIMAT:
    for versi in (1, 2):
        wav = model.generate(text=teks, reference_wav_path=ACUAN, prompt_wav_path=ACUAN,
                             prompt_text=ACUAN_TEKS, cfg_value=2.0, inference_timesteps=20)
        sf.write(os.path.join(HASIL, f'{kode}-{versi}.wav'), wav, SR)
print('SELESAI')
```
Catatan: `inference_timesteps` 10 = lebih cepat, 20 = lebih teliti (dipakai di proyek sebelumnya).

## 8. Rencana kerja yang saya mau
1. AI menjelaskan cara merekam (singkat), saya merekam 3–5 klip acuan ±10–20 detik + transkrip, taruh di Drive.
2. AI membuat notebook uji: tiap klip acuan dipakai untuk mengucapkan 2–3 kalimat yang sama, 2 versi masing-masing → saya pilih klip acuan terbaik.
3. Pakai klip terbaik untuk kalimat-kalimat yang saya butuhkan.
4. Kalau kemiripan masih kurang: lanjut ke fine-tuning LoRA (rekam 5–10 menit), cek dulu kebutuhan GPU-nya.

## 9. Etika
Hanya mengklon **suara saya sendiri** (atau orang yang sudah setuju). Saat diunggah ke YouTube/TikTok, tandai sebagai **konten dibuat dengan AI**.

## 10. Kalimat pembuka untuk sesi baru
> "Baca file ini. Saya mau klon suara saya pakai VoxCPM2 di Google Colab gratis. Mulai dari langkah 1 di bagian 8."

## Sumber
- [Model card VoxCPM2 (Hugging Face)](https://huggingface.co/openbmb/VoxCPM2)
- [README VoxCPM (GitHub, salinan)](https://github.com/IgorOffline/OpenBMB-VoxCPM)
- [README resmi via jsDelivr](https://cdn.jsdelivr.net/gh/openbmb/voxcpm@main/README.md)
- [Paket voxcpm (PyPI)](https://pypi.org/project/voxcpm)

## 11. Progres (2026-12-08)
- Klon cepat **terbukti sangat mirip** (5 acuan, naskah di `panduan-rekam.md`, rekaman di Drive `Klon Suara/`). Pemakaian Colab: total RAM sistem + GPU ±19–20 GB, masih muat di T4 gratis.
- Notebook awal (`notebooks/archive/`) memakai path lama `Klon Suara/`. Sejak 2026-12-09 semua pindah ke `MyDrive/claude/vo-studio/` (lihat README); alat utama = `notebooks/studio.ipynb`.
- Berikutnya: tentukan peta final + rekam ulang acuan yang lemah → notebook produksi dengan naskah bertag `[situasi]`.
