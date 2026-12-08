# Panduan rekam — bahan mentah klon suara (VoxCPM2)

Yang perlu kamu rekam: **5 klip acuan, masing-masing ±12–18 detik**, membaca naskah di bawah. Karena kamu membaca naskah, transkripnya sudah otomatis ada di notebook — kamu tidak perlu mengetik apa-apa.

## Cara merekam (singkat)
- Ruangan **sunyi** (matikan kipas/AC/musik). Kamar yang ada kasur/lemari lebih bagus dari ruangan kosong yang bergema.
- HP/mic **15–20 cm** dari mulut, posisi tetap sama untuk semua klip.
- Bicara **natural**, jangan dibuat-buat. Jeda 1 detik sebelum mulai dan sesudah selesai.
- **Tanpa filter/efek** aplikasi. Simpan kualitas tertinggi (WAV kalau bisa; m4a dari Voice Memos/Rekaman Suara juga boleh).
- **Baca persis** naskahnya. Kalau salah ucap, tersendat, atau keluar "eh" → **rekam ulang** klip itu.
- Dengarkan lagi tiap rekaman: ada bunyi berisik/klik/gema? Rekam ulang.

## Naskah (baca satu per satu, simpan dengan nama file persis)

### `acuan-1.wav` — Biasa / netral
> Halo, nama saya Riziyan. Hari ini saya sedang merekam suara untuk percobaan. Saya membaca kalimat ini dengan santai dan jelas, tanpa terburu-buru, supaya setiap kata terdengar dengan baik. Terima kasih sudah mendengarkan.

### `acuan-2.wav` — Narasi / gaya VO
> Di sebuah kota kecil di pinggir pantai, hiduplah seorang anak yang selalu memandangi laut setiap sore. Ia percaya, suatu hari nanti, ombak akan membawanya pergi ke tempat yang belum pernah dilihat siapa pun.

### `acuan-3.wav` — Ceria
> Wah, akhirnya akhir pekan datang juga! Pagi ini cuacanya cerah sekali, langitnya biru, dan udaranya segar. Rasanya pas banget buat jalan-jalan, makan enak, terus kumpul bareng teman-teman. Yuk, kita mulai harinya dengan semangat!

### `acuan-4.wav` — Pelan / lembut
> Malam sudah larut, dan rumah terasa begitu sunyi. Lampu kamar menyala redup. Aku duduk di dekat jendela, mendengarkan hujan yang turun perlahan, sambil mengingat semua hal kecil yang pernah membuatku tersenyum.

### `acuan-5.wav` — Santai ngobrol
> Jadi gini, kemarin aku coba masak nasi goreng sendiri. Awalnya kelihatan gampang, ternyata nasinya malah lengket semua. Ya sudah, aku makan aja, rasanya lumayan kok. Lain kali aku mau coba lagi, pasti lebih enak.

Tips nada: acuan-2 seperti narator film/dokumenter; acuan-3 senyum sambil bicara; acuan-4 pelan seperti cerita malam; acuan-5 seperti ngobrol sama teman. Minimal rekam 3 dulu juga sudah bisa diuji.

## Taruh di Google Drive
```
MyDrive/
└── Klon Suara/
    ├── acuan-1.wav
    ├── acuan-2.wav
    ├── acuan-3.wav
    ├── acuan-4.wav
    ├── acuan-5.wav
    └── uji-acuan-voxcpm2.ipynb   ← buka ini di Colab
```
Hasil nanti muncul otomatis di `Klon Suara/hasil/` (mentah) dan `Klon Suara/hasil/rapi/` (sudah dirapikan).

## Lalu
1. Buka `uji-acuan-voxcpm2.ipynb` di Colab → `Runtime → Change runtime type → T4 GPU` → `Runtime → Run all`.
2. Dengarkan perbandingan di sel terakhir (3 kalimat × 2 versi per acuan).
3. Kabari acuan mana yang paling mirip → dipakai untuk kalimat-kalimat yang kamu butuhkan.

## Kalimat uji (sama untuk semua acuan)
- **k01**: Selamat datang di channel saya. Di video kali ini, kita akan membahas sesuatu yang menarik.
- **k02**: Tidak ada yang tahu apa yang akan terjadi besok, tapi aku memilih untuk tetap melangkah.
- **k03**: Harga barang ini cuma dua puluh lima ribu rupiah. Murah banget, kan? Ayo buruan sebelum habis!

Etika: hanya suara sendiri; tandai sebagai konten AI saat diunggah ke YouTube/TikTok.
