---
# Konfigurasi Hugging Face Space (dibaca HF, GitHub menampilkannya sebagai tabel).
title: Sigap RI AI
emoji: 🚨
colorFrom: red
colorTo: gray
sdk: gradio
sdk_version: 6.33.0
python_version: "3.12"
app_file: app.py
# Model embedding ikut di-build ke image Space supaya start tidak download ulang.
preload_from_hub:
  - intfloat/multilingual-e5-small
pinned: false
---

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
| 2 | Merge + marker (fungsi murni) | **selesai** |
| 3 | LLM lewat Groq (`openai/gpt-oss-120b`) + orkestrasi siklus | **selesai** |
| 4 | `app.py` Gradio + endpoint API | **selesai** |
| 5 | Deploy ke Space + integrasi backend | integrasi lokal **selesai**, deploy: lihat `../DEPLOY.md` |

## Struktur

```
app.py            # Space Gradio: endpoint API `siklus` untuk backend
sigap_ai/
  config.py       # baca env (.env saat lokal)
  enums.py        # Kategori, Urgensi, RiskLevel, StatusKejadian (sama dengan enum DB backend)
  kontrak.py      # SiklusRequest / SiklusResponse (cermin sigap-be/src/modules/ai/kontrak.ts)
  preprocess.py   # bersihkan_teks(): normalisasi ringan, potong panjang
  embedding.py    # EmbeddingService: e5-small, awalan "query: ", 384 dimensi
  vector.py       # cosine, rata-rata (centroid) kejadian
  kalibrasi.py    # logika sapuan ambang dan saran ambang
  geo.py          # haversine_m (jarak meter)
  merge.py        # gabungkan(): laporan baru -> kejadian (kategori, radius, cosine)
  llm/            # skema.py (JSON schema strict + validasi), prompt.py, klien.py (Groq + retry)
  siklus.py       # jalankan_siklus(): embed -> merge -> LLM -> marker -> SiklusResponse
  marker.py       # hitung_marker(): pendukung/penyangkal unik, is_marker, jadi_marker
scripts/
  cek_embedding.py  # tes cepat model asli
  kalibrasi.py      # CLI kalibrasi dari CSV
  cek_llm.py        # panggil Groq asli dengan fixture (token, latensi, output)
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
python -m scripts.cek_llm openai/gpt-oss-120b openai/gpt-oss-20b   # butuh GROQ_API_KEY
ruff check . && ruff format --check .
python app.py                       # jalankan endpoint lokal di http://127.0.0.1:7860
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
- **Merge:** kandidat = kategori sama, jarak <= `AI_MERGE_RADIUS_M` (500 m) dari lokasi
  kejadian, cosine >= `AI_MERGE_THRESHOLD`; dipilih cosine tertinggi. Lokasi kejadian =
  rata-rata lokasi anggota. Kejadian baru di siklus yang sama ikut jadi kandidat.
- **Marker (keputusan terbuka #2, disetujui):** pelapor selalu pendukung; user lain dinilai
  dari saldo vote Benar − Tidak benar di laporan kejadian itu (positif pendukung, negatif
  penyangkal, nol diabaikan). `is_marker` butuh minimal satu laporan relevan, pendukung
  >= 3 (2 kalau darurat), dan pendukung > penyangkal.
- **LLM (Groq):** satu panggilan per kota per siklus, hanya untuk kejadian yang punya laporan
  `is_relevan` null (maks `LLM_MAX_LAPORAN`). Structured output `json_schema` strict +
  `reasoning_effort=low` (dicek jalan bersamaan di Groq, 2 Des 2026). Output divalidasi ulang
  (id dikenal, `report_ids` anggota kejadian, judul <= 150, kronologi urut; judul boleh null hanya bila semua laporannya tidak
  relevan). Retry sekali; 429 ditunggu sesuai `retry-after` (total <= 60 detik) tanpa dihitung gagal;
  gagal → `ai_available=false`, judul/kronologi lama dipertahankan, `is_relevan` tetap null
  sehingga otomatis dicoba siklus berikutnya. Tidak ada LLM yang perlu dipanggil →
  `ringkasan=null`, `ai_available=true` (false kalau `GROQ_API_KEY` kosong).
- **Model:** `openai/gpt-oss-120b`. Uji fixture: 120b ~2 s / ~2,5K token, rekomendasinya
  relevan; 20b ~1,4 s / ~2,2K token tapi rekomendasinya melantur ("alat pemadam kebakaran"
  untuk banjir).
- **Endpoint (`app.py`):** satu API Gradio `siklus` (input/output JSON sesuai kontrak), dipanggil
  backend lewat `/gradio_api/call/siklus` + SSE. Kalau `AI_SERVICE_TOKEN` diisi, header
  `Authorization: Bearer <token>` wajib cocok; kosong = tidak dicek, hanya aman untuk Space privat.
  Request salah kontrak / token salah / error internal → `gr.Error` (backend terima `event: error`,
  detail internal hanya di log). ZeroGPU hanya membungkus embedding (`@spaces.GPU`) dan
  hanya bila `EMBED_DEVICE=cuda`; `cpu` tidak memakai kuota GPU. Panggilan Groq di luar GPU. Antrian 1 request sekaligus. Gradio tidak ada di `requirements.txt` karena
  Space memasangnya dari `sdk_version`; untuk lokal ada di `requirements-dev.txt`.
- **Ganti model atau presisi = hitung ulang** semua embedding di database dan kalibrasi
  ulang. Vektor dari model berbeda tidak bisa dibandingkan.
