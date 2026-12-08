# Peta ekspresi suara klon (VoxCPM2)

> Disusun 2026-12-08 dari penilaian telinga Riziyan atas hasil uji acuan-1…5.
> Prinsip: **ekspresi hasil ikut acuannya** → satu acuan = satu ekspresi. Jangan tambah deskripsi emosi di teks.
> File VO yang dipakai di video = **hasil generate model**. Rekaman acuan hanya "cetakan".

## Sudah ada (tidak perlu rekam ulang)

| Tag | File (`voices/riziyan/`) | Cocok untuk |
|---|---|---|
| `[hangat]` | `hangat.wav` (dulu acuan-1) | story calm, melow, love story, curhat, mesra, motivasi harian, nasehat, mengayomi |
| `[ceria]` | `ceria.wav` (dulu acuan-5) | netral agak happy, riang, opening konten (bukan jualan) |
| `[lesu]` | `lesu.wav` (dulu acuan-4) | ngantuk, malas, lemas |
| `[datar]` | `datar.wav` (dulu acuan-3) | cadangan: netral yang benar-benar flat, tanpa ekspresi |
| `[tegas]` | `tegas.wav` (dulu acuan-2) | cadangan: formal/komando, kaku ("tegaaap grak") |

## Cara rekam (berlaku untuk semua)
- Kondisi **sama seperti kemarin**: ruangan, mic, jarak 15–20 cm, setelan Audacity. Supaya warna suara konsisten.
- **Satu emosi dari awal sampai akhir klip.** Energi campur → hasil nanggung.
- **Lebihkan ±120%.** Model cenderung meratakan ekspresi.
- **Baca persis** naskahnya. Improvisasi boleh, asal kabari teks yang benar-benar diucapkan.
- Rekam **2–3 take**, pilih yang paling kena, export **WAV**, nama file persis seperti tabel.
- `teriak` / `marah`: **mundur ±40 cm atau turunkan gain** supaya tidak clipping (Audacity: jangan sampai meter merah).
- `bisik`: dekatkan sedikit (±10 cm), hindari napas meniup langsung ke mic. Ini paling eksperimental karena bisikan tidak punya nada, jadi hasil klon belum tentu bagus.

## Upload
Semua ke **`MyDrive/claude/vo-studio/voices/riziyan/`**. Transkrip `.txt`-nya sudah disiapkan oleh migrasi; cukup upload `.wav` dengan nama yang sama. Kalau improvisasi, edit `.txt`-nya.

## Daftar rekam

### A. Wajib

**`netral.wav`**: penjelasan, tutorial, info. Yakin dan jelas seperti menjelaskan ke teman (tidak se-flat `datar`)
> Oke, jadi begini. Sebelum mulai, ada tiga hal yang perlu kamu tahu. Pertama, siapkan semuanya dari awal. Kedua, kerjakan pelan-pelan. Dan ketiga, jangan takut salah, karena dari situ kita belajar.

**`narator.wav`**: pencerita drama. Mengalir, ada tarikan dan jeda, tidak kaku
> Namanya Nara. Setiap pagi, ia berjalan melewati jalan yang sama, menyapa orang yang sama, dan tersenyum seolah semuanya baik-baik saja. Tapi tidak ada yang tahu, hari itu akan mengubah hidupnya selamanya.

**`jualan.wav`**: promo / affiliate. Senyum, meyakinkan, tempo agak cepat, energi tinggi stabil
> Kamu masih bingung cari yang pas? Tenang, ini jawabannya! Bahannya adem, modelnya kekinian, dan harganya bikin kaget saking murahnya. Stoknya terbatas banget, jadi langsung klik keranjang kuning sekarang juga, ya!

### B. Emosi kuat

**`sedih.wav`**: sedih dalam, lebih berat dari `hangat`. Pelan, berat, suara agak bergetar
> Aku sudah berusaha sekuat yang aku bisa. Tapi ternyata, itu tetap nggak cukup. Malam ini aku cuma pengen diam, nangis sebentar, dan berharap besok rasanya nggak sesakit hari ini.

**`marah.wav`**: marah emosional. Keras, tajam, tapi tidak pecah
> Cukup! Aku sudah sabar dari tadi. Kamu pikir aku nggak tahu apa yang kamu lakukan di belakangku? Jangan pernah anggap aku bodoh. Mulai sekarang, urusan kita selesai!

**`teriak.wav`**: memanggil dari jauh, panik/heboh (beda dari marah)
> Woi! Tunggu! Jangan pergi dulu! Barangmu ketinggalan di sini! Hei, dengar nggak sih? Berhenti sebentar! Ya ampun, cepat banget larinya. Tolong, ada yang bisa hentikan dia?

**`takut.wav`**: ketakutan, memohon. Napas pendek, suara bergetar
> Tolong, jangan dekati aku. Aku nggak tahu apa-apa, sumpah. Aku cuma lewat sini. Kumohon, biarkan aku pergi. Aku janji nggak akan bilang ke siapa pun. Tolong, aku takut sekali.

**`kaget.wav`**: terkejut, tidak percaya. Nada naik, cepat
> Hah? Serius? Kamu nggak bercanda, kan? Ya ampun, aku sampai nggak bisa ngomong apa-apa. Dari kapan? Kok nggak ada yang kasih tahu aku? Astaga, ini benar-benar di luar dugaan!

**`serem.wav`**: horor / misteri. Rendah, pelan, setengah berbisik, menahan napas
> Jam dua belas malam. Rumah itu seharusnya kosong. Tapi dari lantai atas, terdengar suara langkah kaki, pelan, mendekat. Aku menahan napas. Lalu, pintu kamarku terbuka sendiri, tanpa ada siapa pun di sana.

### C. Gaya / karakter

**`semangat.wav`**: motivasi berapi-api (beda dari `hangat` yang kalem)
> Dengar, kamu bisa! Jangan menyerah cuma karena satu kegagalan. Semua orang hebat pernah jatuh. Bedanya, mereka bangkit lagi. Jadi angkat kepalamu, tarik napas, dan buktikan hari ini kalau kamu lebih kuat!

**`manja.wav`**: merengek manis, nada naik-turun, sedikit dipanjangkan
> Ih, kok gitu sih? Aku kan cuma pengen ditemenin sebentar aja. Ayo dong, jangan sibuk terus. Sekali ini aja, ya? Nanti aku traktir es krim deh, janji. Masa nggak mau, sih?

**`menggoda.wav`**: ngeledek / iseng sambil senyum
> Cie, yang dari tadi senyum-senyum sendiri. Hayo, lagi mikirin siapa? Nggak usah pura-pura deh, mukamu merah tuh. Udah, ngaku aja, aku nggak bakal bilang siapa-siapa, kok.

**`sinis.wav`**: nyindir, sarkas, datar tapi tajam
> Oh, hebat banget ya kamu. Datang terlambat, nggak bawa apa-apa, terus sekarang mau ikut makan. Luar biasa. Mungkin besok-besok kamu sekalian minta dijemput pakai karpet merah, ya?

**`desah.wav`**: menghela napas, capek, pasrah. Mulai dengan helaan "hah..." yang benar-benar terdengar
> Hah... capek banget hari ini. Kerjaan nggak ada habisnya, dari pagi sampai malam. Pengennya sih rebahan aja, matiin HP, terus tidur sampai besok siang. Tapi ya sudahlah, mau gimana lagi.

**`bisik.wav`** (eksperimental): berbisik penuh, rahasia
> Sst, pelan-pelan. Jangan sampai mereka dengar. Aku tahu tempat persembunyiannya. Kita tunggu sampai lampunya mati, terus kita jalan lewat pintu belakang. Siap? Ikuti aku, jangan bersuara.

## Setelah upload
Kabari → notebook uji disesuaikan (tiap acuan baru diuji 2–3 kalimat bernada sama) → yang belum kena direkam ulang → peta final → notebook produksi `[tag] kalimat`.
