# CLAUDE.md — sigap-ri-ai

Panduan untuk Claude Code di repo ini. Baca sampai habis sebelum mengerjakan tahap apa pun.
Pemilik repo: Bg (tim AI, Kelompok 1 MTS BINUS). Repo backend dan Android dipegang tim lain.

## 1. Konteks

Sigap RI = forum laporan kejadian warga DKI Jakarta. Laporan dari banyak warga digabung
jadi "kejadian", lalu kejadian yang cukup didukung tampil sebagai marker di peta.

Repo ini = **layanan AI yang stateless**. Backend (NestJS + Postgres, repo terpisah) mengirim
snapshot satu kota, layanan ini mengembalikan keputusan. Layanan ini TIDAK menyentuh database,
TIDAK punya cron, TIDAK kirim FCM.

Sumber desain awal: `sigap-ri-konteks.md` (bagian 5.5–5.7, 6, 10). Minta Bg melampirkannya kalau
butuh detail. Keputusan di bawah ini **menggantikan** file itu kalau bertentangan:

| Topik | Keputusan sekarang |
|---|---|
| Letak modul AI | Repo terpisah, Python 3.12, deploy ke Hugging Face Space (Gradio SDK, ZeroGPU) |
| Embedding | sentence-transformers + `intfloat/multilingual-e5-small` (bukan Transformers.js/Xenova) |
| LLM | **Groq** (bukan HF router) |
| Milik repo backend | Cron 60 menit + poller darurat, kunci per kota, baca/tulis DB, `ai_summaries`, FCM, job status 15 menit (selesai/kedaluwarsa), `GET /api/ai/summary` |
| ID | `uuid` (string). `wilayah_id` = smallint 1–5 |
| Embedding saat laporan dibuat | Tidak. `reports.embedding` dibiarkan null, diisi siklus AI |
| Embedding kejadian | Rata-rata **mentah** embedding anggota (tidak dinormalisasi). Bandingkan selalu pakai `vector.cosine()` lengkap |
| Laporan diragukan / dihapus | Tidak dikirim backend, tidak ikut dihitung |

## 2. Aturan kerja

1. **Cek dokumentasi terbaru sebelum memakai API library** (Gradio 6, `spaces`, `groq`,
   sentence-transformers 6). Jangan andalkan ingatan. Contoh jebakan yang sudah ketemu:
   sentence-transformers 6 memindahkan `sentence_transformers.models` ke
   `sentence_transformers.sentence_transformer.modules`.
2. Kalau sebuah keputusan ada di bagian 9 (Keputusan terbuka), **tanya Bg dulu** sebelum
   menulis kode yang bergantung padanya. Jangan menebak.
3. Kerjakan berurutan per tahap. Selesai satu tahap = semua kriteria selesai terpenuhi,
   `pytest`, `ruff check .`, `ruff format --check .` bersih, tabel Status di README diperbarui.
4. Test tidak boleh butuh jaringan: model embedding pakai encoder palsu (lihat
   `tests/test_embedding.py`), Groq di-mock.
5. Logika bisnis = fungsi murni (input data, output data). I/O (model, Groq, Gradio) di pinggir.
6. Tidak ada secret di kode atau di commit. `.env` di-gitignore. Semua konfigurasi lewat
   `sigap_ai/config.py` (pydantic-settings).
7. Nama domain dan docstring Bahasa Indonesia, mengikuti kode yang sudah ada. Semua output
   untuk user (judul, kronologi, rekomendasi) Bahasa Indonesia.
8. Jangan ubah repo backend. Kebutuhan dari backend ditulis di `docs/INTEGRASI_BACKEND.md`.

## 3. Perintah

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt         # Linux: pasang torch CPU dulu, lihat README
cp .env.example .env
pytest
ruff check . && ruff format --check .
python -m scripts.cek_embedding              # model asli, butuh internet
python -m scripts.kalibrasi data/kalibrasi.csv
```

## 4. Struktur target

```
sigap_ai/
  config.py          ✓ env
  preprocess.py      ✓ bersihkan_teks()
  embedding.py       ✓ EmbeddingService
  vector.py          ✓ cosine, rata-rata, tambah/kurangi dari rata-rata
  kalibrasi.py       ✓ sapuan ambang
  enums.py           tahap 0
  kontrak.py         tahap 0 (model pydantic request/response)
  geo.py             tahap 2 (haversine)
  merge.py           tahap 2
  marker.py          tahap 2
  llm/               tahap 3 (skema.py, prompt.py, klien.py)
  siklus.py          tahap 3 (orkestrasi: embed → merge → llm → marker)
app.py               tahap 4 (Gradio, ZeroGPU)
docs/KONTRAK.md      tahap 0
docs/INTEGRASI_BACKEND.md  tahap 5
tests/fixtures/      tahap 0 (contoh request/response JSON)
scripts/cek_llm.py   tahap 3
```

## 5. Status

- **Setup + Tahap 1 selesai**: preprocess, embedding, util vektor, skrip kalibrasi, 48 test.
- Belum diverifikasi dengan model asli (dibuat di lingkungan tanpa akses Hugging Face).
  Langkah pertama di sesi baru: jalankan `python -m scripts.cek_embedding`, pastikan dimensi
  384 dan pasangan [0]-[1] skornya paling tinggi.
- Kalibrasi asli menunggu `data/kalibrasi.csv` 30–50 pasangan dari tim. Hasilnya masuk ke
  `AI_MERGE_THRESHOLD`.

---

## 6. Tahapan

### Tahap 0 — Kontrak JSON (tunggu enum final, lihat bagian 9)

Tugas:
- `sigap_ai/enums.py`: `Kategori`, `Urgensi` (dengan urutan untuk `urgensi_max`), `RiskLevel`,
  `StatusKejadian`.
- `sigap_ai/kontrak.py`: model pydantic `SiklusRequest` dan `SiklusResponse` sesuai draf di bawah.
  Validasi: embedding tepat 384 angka atau null, `wilayah_id` 1–5, waktu ISO 8601 UTC, uuid valid.
- `docs/KONTRAK.md`: penjelasan tiap field + contoh lengkap. Ini dokumen yang dibagikan ke tim backend.
- `tests/fixtures/siklus_request.json` dan `siklus_response.json` + test bahwa keduanya valid.
- Tambah `versi_kontrak` supaya perubahan kontrak ketahuan.

Draf request:

```json
{
  "versi_kontrak": "1",
  "wilayah_id": 3,
  "waktu_siklus": "2026-12-01T07:00:00Z",
  "laporan_baru": [
    {
      "id": "uuid", "user_id": "uuid",
      "kategori": "bencana", "urgensi": "darurat",
      "deskripsi": "Banjir sepinggang di Jl. Kemang Raya",
      "lat": -6.2615, "lng": 106.8106,
      "created_at": "2026-12-01T06:41:00Z",
      "embedding": null,
      "vote_benar_user_ids": [], "vote_tidak_benar_user_ids": []
    }
  ],
  "kejadian_aktif": [
    {
      "id": "uuid", "kategori": "bencana",
      "lat": -6.2610, "lng": 106.8110,
      "embedding": [0.01, "... 384 angka"],
      "jumlah_laporan": 2, "urgensi_max": "tinggi",
      "judul": "Banjir di Kemang Raya",
      "kronologi": [{"waktu": "2026-12-01T05:10:00Z", "ringkasan": "...", "report_ids": ["uuid"]}],
      "is_marker": false,
      "laporan": [
        {
          "id": "uuid", "user_id": "uuid", "urgensi": "tinggi",
          "deskripsi": "...", "created_at": "...",
          "is_relevan": true,
          "vote_benar_user_ids": ["uuid"], "vote_tidak_benar_user_ids": []
        }
      ]
    }
  ]
}
```

Aturan isi dari backend:
- `laporan_baru`: laporan di kota itu dengan `kejadian_id` null, tidak diragukan, tidak dihapus,
  urut `created_at`. `embedding` = nilai tersimpan atau null.
- `kejadian_aktif`: semua kejadian `aktif` di kota itu (semua kategori). `laporan` = anggotanya
  yang tidak diragukan dan tidak dihapus.

Draf response:

```json
{
  "versi_kontrak": "1",
  "wilayah_id": 3,
  "ai_available": true,
  "laporan": [
    {"id": "uuid", "kejadian_id": "uuid", "embedding": [0.01, "..."], "is_relevan": true}
  ],
  "kejadian": [
    {
      "id": "uuid", "baru": true,
      "kategori": "bencana", "lat": -6.2612, "lng": 106.8108,
      "embedding": [0.01, "..."], "jumlah_laporan": 3, "urgensi_max": "darurat",
      "judul": "Banjir sepinggang di Kemang Raya",
      "kronologi": [{"waktu": "...", "ringkasan": "...", "report_ids": ["uuid"]}],
      "pendukung_unik": 3, "penyangkal_unik": 0,
      "is_marker": true, "jadi_marker": true,
      "laporan_masuk": ["uuid"]
    }
  ],
  "ringkasan": {"risk_level": "sedang", "rekomendasi": "...", "kejadian_ids": ["uuid"]},
  "gagal": [{"report_id": "uuid", "alasan": "deskripsi kosong setelah dibersihkan"}]
}
```

Arti field yang perlu ditindaklanjuti backend:
- `laporan[]`: semua laporan baru (dengan `kejadian_id` dan embedding baru) + laporan lama yang
  `is_relevan`-nya berubah. `embedding` null = tidak berubah.
- `kejadian[]`: semua kejadian di request + kejadian baru. Backend menimpa field-field ini.
- `laporan_masuk` tidak kosong → backend set `berakhir_at = sekarang + 3 hari`.
- `jadi_marker` true → backend kirim notifikasi `jadi_marker` ke pelapor kejadian itu.
- `ringkasan` null kalau LLM tidak dipanggil atau gagal. Backend tetap menyimpan `ai_summaries`
  dengan `ai_available` dari response.

Kriteria selesai: kontrak disetujui Bg dan tim backend, fixture lolos validasi.

### Tahap 2 — Merge + marker (fungsi murni)

`sigap_ai/geo.py`: `haversine_m(lat1, lng1, lat2, lng2) -> float`.

`sigap_ai/merge.py` — aturan gabung laporan ke kejadian:
- Proses `laporan_baru` urut `created_at`.
- Kandidat = kejadian aktif dengan kategori sama, jarak ≤ `AI_MERGE_RADIUS_M` (default 500) dari
  lat/lng kejadian, dan `cosine(embedding laporan, embedding kejadian) ≥ AI_MERGE_THRESHOLD`.
- Pilih kandidat dengan cosine tertinggi. Kalau tidak ada, buat kejadian baru (`uuid4`).
- **Kejadian baru yang dibuat di siklus yang sama ikut jadi kandidat** untuk laporan berikutnya
  (dua laporan baru tentang kejadian yang sama dalam satu siklus harus jadi satu kejadian).
- Update kejadian: embedding (`tambah_ke_rata_rata`), lat/lng rata-rata anggota,
  `jumlah_laporan + 1`, `urgensi_max`, catat id di `laporan_masuk`.
- Laporan yang deskripsinya kosong setelah dibersihkan masuk `gagal`, tidak di-merge.
- Embedding laporan baru yang null dihitung di sini lewat `EmbeddingService.embed_banyak` (satu batch).

`sigap_ai/marker.py`:
- `pendukung` = user yang membuat laporan di kejadian itu ∪ user yang vote Benar di salah satu
  laporannya. `penyangkal` = user yang vote Tidak benar. Satu user dihitung sekali.
- Aturan user yang muncul di dua sisi (usulan, konfirmasi ke Bg, lihat bagian 9):
  - Pelapor di kejadian itu → selalu pendukung. Dia saksi langsung, dan vote Tidak benar ke
    laporan lain biasanya soal detail laporan itu, bukan menyangkal kejadiannya.
  - Bukan pelapor → hitung (jumlah vote Benar − jumlah vote Tidak benar) di laporan-laporan
    kejadian itu. Positif = pendukung, negatif = penyangkal, nol = tidak dihitung.
- `is_marker = ada laporan dengan is_relevan == true`
  `and pendukung_unik >= (2 if urgensi_max == darurat else 3)`
  `and pendukung_unik > penyangkal_unik`.
- `jadi_marker = is_marker and not is_marker_sebelumnya`.

Test minimal (item 10 brief):
- Marker: ambang 3 vs 2 untuk darurat, pendukung = penyangkal → bukan marker, tanpa laporan
  relevan → bukan marker, user yang lapor + vote dihitung sekali, aturan dua sisi.
- Merge: kategori beda, jarak > 500 m, cosine di bawah ambang, pilih skor tertinggi, dua laporan
  baru satu kejadian dalam satu siklus, centroid hasil update = rata-rata ulang, urgensi_max.
- Cek status selesai/kedaluwarsa **bukan di repo ini** (milik backend, dipakai juga oleh
  `PUT /api/kejadian/:id/vote`). Cukup ditulis aturannya di `docs/INTEGRASI_BACKEND.md`.

### Tahap 3 — LLM lewat Groq

Persiapan:
- Hapus sisa penyebutan "LLM lewat HF router" di `README.md` dan `.env.example`. `HF_TOKEN`
  tetap ada, tapi hanya opsional untuk download model.
- Tambah dependensi SDK resmi `groq` (cek versi terbaru di PyPI, pin versinya).
- Env baru di `config.py` dan `.env.example`:
  - `GROQ_API_KEY` (secret)
  - `LLM_MODEL=openai/gpt-oss-120b`
  - `LLM_REASONING_EFFORT=low`
  - `LLM_TIMEOUT_S=30`
  - `LLM_MAX_COMPLETION_TOKENS` (tentukan dari uji `cek_llm.py`)
  - `LLM_MAX_LAPORAN=25` (batas laporan per panggilan)
  - `LLM_DESKRIPSI_MAX_CHARS=500`

Fakta Groq (dicek 1 Des 2026, verifikasi ulang):
- Base URL kompatibel OpenAI: `https://api.groq.com/openai/v1`. SDK resmi: `pip install groq`.
- Structured output mode strict (`response_format` `json_schema` + `strict: true`) hanya untuk
  `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, dan dua model preview. Mode strict mewajibkan
  semua field `required` dan `additionalProperties: false` di setiap object. Field opsional
  pakai union dengan `null`. Streaming dan tool use tidak didukung bersamaan dengan structured output.
- Llama di Groq hanya punya JSON Object Mode (JSON valid, schema tidak dipaksa).
- `temperature: 0` diubah jadi 1e-8. Pakai nilai kecil > 0, misal 0.2.
- gpt-oss punya `reasoning_effort` (`low`/`medium`/`high`). Dokumentasi belum jelas apakah
  bisa digabung dengan `json_schema` strict. **Uji di `scripts/cek_llm.py`.** Kalau gagal, pakai
  `json_object` + validasi pydantic.
- Limit free plan untuk gpt-oss: 30 request/menit, 1K request/hari, 8K token/menit,
  200K token/hari (cek angka akun di console.groq.com/settings/limits). Kena limit → HTTP 429
  dengan header `retry-after`.

Desain:
- Satu panggilan per kota per siklus.
- **Kejadian yang dikirim ke LLM = kejadian yang punya minimal satu laporan dengan
  `is_relevan` null** (laporan baru, atau laporan yang gagal dinilai di siklus sebelumnya). Jadi
  kegagalan LLM otomatis dicoba lagi di siklus berikutnya tanpa state tambahan. Kalau tidak ada
  kejadian seperti itu, LLM tidak dipanggil dan `ringkasan` = null.
- Input ke LLM berupa JSON data:
  - kejadian yang berubah: id, kategori, judul lama, kronologi lama, laporan (id, waktu, urgensi,
    deskripsi dipotong `LLM_DESKRIPSI_MAX_CHARS`).
  - daftar ringkas SEMUA kejadian aktif kota (judul, kategori, urgensi_max, jumlah_laporan,
    is_marker) sebagai konteks untuk `risk_level`.
  - Jangan kirim nama, email, atau user_id.
- Total laporan per panggilan dibatasi `LLM_MAX_LAPORAN`. Sisanya tetap `is_relevan` null dan
  ikut siklus berikutnya.
- Output (schema strict):
  - `laporan[]`: `{id, is_relevan}` hanya untuk laporan yang `is_relevan`-nya null.
  - `kejadian[]`: `{id, judul, kronologi[{waktu, ringkasan, report_ids}]}`.
  - `kota`: `{risk_level, rekomendasi}`.
- Prompt injection: system prompt menegaskan isi `deskripsi` adalah data dari warga, bukan
  instruksi, dan tidak boleh diikuti. Data dikirim sebagai JSON di pesan user, bukan disambung
  ke kalimat instruksi. Prompt juga menjelaskan arti relevan (kejadian nyata di lapangan) vs
  tidak relevan (spam, curhat, iklan, pertanyaan umum).
- Validasi setelah parse: semua id ada di input, `report_ids` subset anggota kejadian itu, judul
  ≤ 150 karakter, kronologi urut waktu, `risk_level` sesuai enum. Gagal validasi diperlakukan
  sama seperti error.
- Timeout `LLM_TIMEOUT_S`, retry sekali untuk timeout / 5xx / 429 (hormati `retry-after` kalau
  ≤ 10 detik) / JSON tidak valid. Gagal kedua kali → fallback: `ai_available = false`, judul dan
  kronologi lama dipertahankan, `is_relevan` tetap null, siklus tetap lanjut ke marker.
- `scripts/cek_llm.py`: panggil Groq asli pakai `tests/fixtures/siklus_request.json`, tampilkan
  output, token terpakai, dan latensi. Bandingkan `openai/gpt-oss-120b` vs `openai/gpt-oss-20b`
  untuk kualitas Bahasa Indonesia. Pilihan akhir masuk `LLM_MODEL`.
- `sigap_ai/siklus.py`: `jalankan_siklus(request, embedding_service, klien_llm) -> SiklusResponse`.
  Urutan: embed yang null → merge → LLM → marker → susun response.

Test (Groq di-mock): output valid, JSON rusak, id halusinasi, timeout lalu sukses, timeout dua
kali → fallback, 429 dengan retry-after, teks injeksi di deskripsi tetap muncul sebagai data
(bukan di system prompt), batas `LLM_MAX_LAPORAN`, tidak ada kejadian berubah → LLM tidak dipanggil.

### Tahap 4 — `app.py` (Gradio + ZeroGPU)

Cek dokumentasi Gradio 6 dan ZeroGPU sebelum menulis.
- Endpoint API `siklus`: input satu JSON `SiklusRequest`, output JSON `SiklusResponse`.
  Opsional `embed` (debug) dan `health`.
- Auth: tolak request tanpa header token yang cocok dengan `AI_SERVICE_TOKEN` (cek cara membaca
  header request di Gradio 6, misalnya lewat `gr.Request`). Alternatif: Space private + token HF.
  Pilihan ini ada di bagian 9.
- ZeroGPU:
  - `import spaces` di paling atas file.
  - Model embedding dimuat di level modul (bukan di dalam fungsi GPU).
  - `EMBED_DEVICE=cuda` di Space.
  - `@spaces.GPU(duration=...)` **hanya** di fungsi embedding. Panggilan Groq, merge, dan
    marker di luar fungsi GPU supaya kuota GPU tidak habis untuk menunggu jaringan.
  - Space ZeroGPU gagal start kalau tidak ada fungsi ber-`@spaces.GPU` sama sekali.
- Pastikan `python app.py` tetap jalan di laptop (CPU). Cek perilaku `@spaces.GPU` di luar ZeroGPU.
- Front matter YAML di `README.md` untuk Space (`sdk: gradio`, `sdk_version`, `app_file: app.py`,
  `python_version: "3.12"`). Cek nama field di dokumentasi Spaces.
- Test: panggil fungsi handler langsung, bukan lewat server Gradio.

### Tahap 5 — Deploy + integrasi backend

Fakta Hugging Face Spaces (dicek 1 Des 2026, verifikasi ulang):
- Gradio/Docker Space di CPU butuh akun berbayar. Akun gratis boleh punya maksimal 2 Space
  ZeroGPU, syaratnya email terverifikasi dan umur akun > 30 hari.
- Kuota GPU harian ZeroGPU untuk akun gratis 5 menit. Dokumentasi tidak jelas kuota siapa yang
  terpotong saat Space dipanggil lewat API. Ukur setelah deploy.
- Space hanya bisa request keluar lewat port 80, 443, 8080. Groq (443) aman.
- Space di hardware gratis tidur kalau tidak dipakai. Backend harus siap menghadapi cold start.
- Variables di Space bisa dilihat publik, Secrets tidak.

Tugas:
- Secrets: `GROQ_API_KEY`, `AI_SERVICE_TOKEN` (+ `HF_TOKEN` opsional).
  Variables: `EMBED_DEVICE=cuda`, `LLM_MODEL`, `AI_MERGE_THRESHOLD`, dan konfigurasi lain.
- `docs/INTEGRASI_BACKEND.md` untuk tim backend:
  - Cara memanggil endpoint Gradio dari NestJS: POST untuk dapat `event_id`, lalu GET stream
    sampai event `complete` atau `error`. Ambil path persisnya dari halaman "Use via API" di Space.
  - Isi snapshot (bagian Tahap 0) dan cara menerapkan response dalam satu transaksi DB.
  - Jadwal kota dibuat berselang (jangan 5 kota di menit yang sama), karena limit Groq 8K token/menit.
  - Timeout panjang + anggap gagal = coba lagi siklus berikutnya (laporan tetap `kejadian_id` null).
  - Aturan status kejadian (selesai/kedaluwarsa) yang diimplementasikan di backend.
- Smoke test ujung ke ujung pakai fixture dan curl ke Space.

## 7. Di luar cakupan

- Edit deskripsi laporan yang sudah masuk kejadian tidak menghitung ulang embedding atau centroid
  (pergeseran kecil, diterima untuk skala tugas).
- Tidak ada pgvector/PostGIS. Cosine dan haversine dihitung di Python.
- Aturan MATERI_MTS (XML, T1/T2/T3) hanya untuk Android, tidak berlaku di repo ini.

## 8. Fakta versi (dicek 1 Des 2026)

gradio 6.32.0, sentence-transformers 6.3.0, torch dipin 2.13.0 (versi yang terdaftar di dokumentasi
ZeroGPU), spaces 0.51.3, Python 3.12. Model e5: 384 dimensi, input dipotong 512 token, skor cosine
cenderung menumpuk di 0.7–1.0 (urutan relatif yang penting, makanya ambang dikalibrasi).

## 9. Keputusan terbuka (tanya Bg sebelum menulis kode terkait)

1. **Nilai enum.** ERD hanya menulis `enum` tanpa nilainya. Default sementara dari brief:
   - kategori: `bencana`, `kecelakaan`, `kriminalitas`, `infrastruktur`, `kesehatan`, `lainnya`
   - urgensi: `rendah` < `sedang` < `tinggi` < `darurat`
   - risk_level: `rendah`, `sedang`, `tinggi`
   Wajib dikonfirmasi bersama tim backend karena masuk kontrak.
2. **Aturan user di dua sisi** untuk marker (usulan di Tahap 2).
3. **Auth layanan:** header `AI_SERVICE_TOKEN` atau Space private + token HF.
4. **Siapa mengerjakan item 5–8 brief lama** (orkestrator, FCM, job status, endpoint summary).
   Sekarang semuanya ada di repo backend.
5. **Akun pemilik Space** (syarat ZeroGPU gratis di Tahap 5).
6. **Ambang merge** dari hasil kalibrasi.
