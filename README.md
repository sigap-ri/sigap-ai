# sigap-ri-ai

Layanan AI Sigap RI (repo terpisah dari backend). Layanan ini stateless: menerima
snapshot satu kota dari backend, lalu mengembalikan keputusan (embedding, laporan
masuk kejadian mana, judul, kronologi, relevan, marker). Database, cron, kunci per
kota, dan FCM tetap di repo backend.

Target deploy: Hugging Face Space (Gradio SDK, ZeroGPU, Python 3.12).

## Status

| Tahap | Isi | Status |
|---|---|---|
| 0 | Kontrak JSON dengan tim backend (`kontrak.py`, `docs/KONTRAK.md`) | **selesai** (enum masih SEMENTARA) |
| 1 | Preprocess teks, embedding, skrip kalibrasi | **selesai** |
| 2 | Merge + marker (fungsi murni) | belum |
| 3 | LLM lewat HF router | belum |
| 4 | `app.py` Gradio + endpoint API | belum |
| 5 | Deploy ke Space + integrasi backend | belum |

## Struktur

```
sigap_ai/
  config.py       # baca env (.env saat lokal)
  enums.py        # Kategori, Urgensi, RiskLevel, StatusKejadian (sama dengan enum DB backend)
  kontrak.py      # SiklusRequest / SiklusResponse (cermin sigap-be/src/modules/ai/kontrak.ts)
  preprocess.py   # bersihkan_teks(): normalisasi ringan, potong panjang
  embedding.py    # EmbeddingService: e5-small, awalan "query: ", 384 dimensi
  vector.py       # cosine, rata-rata (centroid) kejadian
  kalibrasi.py    # logika sapuan ambang dan saran ambang
scripts/
  cek_embedding.py  # tes cepat model asli
  kalibrasi.py      # CLI kalibrasi dari CSV
data/
  kalibrasi_contoh.csv  # 13 pasangan contoh format, bukan data kalibrasi final
tests/
```

## Setup lokal

Butuh Python 3.12 (sama dengan Space).

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# Linux saja: pasang torch versi CPU dulu supaya tidak ikut download CUDA (beberapa GB)
pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu

pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Isi `HF_TOKEN` di `.env` dengan token read dari akun Hugging Face (opsional untuk tahap 1,
tapi bikin download model lebih lancar).

## Perintah

```bash
pytest                              # semua test, tidak butuh download model
python -m scripts.cek_embedding     # download model asli (sekali), cek dimensi dan skor contoh
python -m scripts.kalibrasi data/kalibrasi.csv
ruff check . && ruff format --check .
```

Run pertama `cek_embedding` akan download `intfloat/multilingual-e5-small`
(kurang lebih 470 MB) ke cache Hugging Face di folder user.

## Kalibrasi ambang merge

1. Salin `data/kalibrasi_contoh.csv` jadi `data/kalibrasi.csv` (file ini di-gitignore
   karena bisa berisi teks laporan asli).
2. Tambah sampai 30–50 pasangan. Kolom: `teks_a,teks_b,label,catatan`, label `sama`/`beda`.
3. Isi pasangan yang **kategorinya sama dan lokasinya berdekatan**, karena di kondisi itu
   cosine yang menentukan gabung atau tidak. Sengaja masukkan kasus susah: kalimat beda
   untuk kejadian sama, kejadian beda di jalan yang sama, teks super pendek, singkatan.
4. Jalankan `python -m scripts.kalibrasi data/kalibrasi.csv`, lalu isi
   `AI_MERGE_THRESHOLD` di `.env` dengan ambang yang disarankan.

Saran utama memprioritaskan nol salah gabung (`--presisi-min 1.0`), karena dua kejadian
beda yang tergabung jadi satu marker lebih berbahaya daripada satu kejadian yang muncul
dua kali. Skor per pasangan disimpan di `hasil/skor_kalibrasi.csv` untuk dicek manual.

## Keputusan desain

- **Preprocessing ringan saja.** NFKC, buang karakter tak terlihat, rapikan spasi, potong
  1000 karakter. Tidak ada lowercase, stopword removal, stemming, hapus tanda baca, atau
  hapus angka: "jalan tidak bisa dilewati" dan "jalan bisa dilewati" harus tetap beda.
- **Yang di-embed hanya deskripsi.** Kategori dan jarak sudah jadi filter keras sebelum
  cosine. Alamat tidak ikut supaya dua kejadian beda di jalan yang sama tidak terlihat mirip.
- **Awalan `query: `** di semua teks, sesuai model card e5 untuk tugas simetris.
- **Embedding kejadian = rata-rata mentah** embedding anggotanya (tidak dinormalisasi),
  supaya bisa diperbarui per laporan (`tambah_ke_rata_rata`). Konsekuensinya,
  perbandingan wajib pakai `cosine()` lengkap, bukan dot product.
- **Ganti model atau presisi = hitung ulang** semua embedding di database dan kalibrasi
  ulang. Vektor dari model berbeda tidak bisa dibandingkan.
