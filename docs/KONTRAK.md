# Kontrak siklus AI (versi 1)

Backend (repo `sigap-be`) memegang database, cron, kunci per kota, dan FCM. Tiap siklus satu kota,
backend mengirim **snapshot** ke layanan ini dan menerapkan **respons** dalam satu transaksi.

| Sisi | File |
|---|---|
| AI (pydantic) | `sigap_ai/kontrak.py`, `sigap_ai/enums.py` |
| Backend (zod + TypeScript) | `sigap-be/src/modules/ai/kontrak.ts` |
| Contoh lengkap | `tests/fixtures/siklus_request.json`, `tests/fixtures/siklus_response.json` (salinan identik di `sigap-be/test/fixtures/ai/`) |

Ubah bentuk apa pun → ubah di kedua repo, salin ulang fixture, naikkan `versi_kontrak`.

## Aturan umum
- ID = UUID string. `wilayah_id` = id tabel `wilayah` di backend (≥ 1). Waktu = ISO 8601 dengan zona (`Z`).
- `embedding` = tepat 384 angka (e5-small) atau `null`.
- Enum (SEMENTARA, belum final tim): kategori `bencana|kecelakaan|kriminalitas|infrastruktur|kesehatan|lainnya`,
  urgensi `rendah<sedang<tinggi<darurat`, risk_level `rendah|sedang|tinggi`.
- Request menolak field asing (`extra="forbid"`); backend mengabaikan field tambahan di respons.

## Request (`SiklusRequest`)
| Field | Isi dari backend |
|---|---|
| `laporan_baru[]` | Laporan kota itu dengan `kejadian_id` null, tidak diragukan, tidak dihapus, urut `created_at`. `embedding` = nilai tersimpan atau null (backend tidak menghitung embedding). |
| `kejadian_aktif[]` | Semua kejadian `aktif` di kota itu (semua kategori). `kronologi` = `[]` bila belum ada. |
| `kejadian_aktif[].laporan[]` | Anggota yang tidak diragukan & tidak dihapus, dengan `is_relevan` tersimpan. |
| `vote_*_user_ids` | User yang vote Benar / Tidak benar di laporan itu. |

## Respons (`SiklusResponse`) dan cara backend menerapkannya
| Field | Tindakan backend (`sigap-be/src/modules/ai/siklus.service.ts`) |
|---|---|
| `laporan[]` | Set `kejadian_id`, `embedding` (bila tidak null), `is_relevan` (bila tidak null). |
| `kejadian[]` `baru=true` | INSERT dengan id dari AI, `berakhir_at = sekarang + 3 hari`. |
| `kejadian[]` `baru=false` | UPDATE kolom milik AI **hanya bila masih `aktif`** (query 7 DATABASE.md). Kalau status sudah diubah backend, laporan untuk kejadian itu tidak ditautkan dan ikut siklus berikutnya. |
| `laporan_masuk` tidak kosong | `berakhir_at = sekarang + 3 hari`. |
| `jadi_marker = true` | Notifikasi `jadi_marker` ke pelapor kejadian itu. |
| `ringkasan` | Disimpan ke `ai_summaries` + notifikasi `ringkasan_kota` (in-app ke pemantau kota, push ke topic `wilayah-{id}`). `null` → ringkasan terakhir dibawa, `ai_available` dari respons. |
| `gagal[]` | Hanya dicatat; laporan tetap `kejadian_id` null. |

## Transport (Tahap 4, `app.py`)
Backend memanggil endpoint Gradio `siklus`: `POST {AI_SERVICE_URL}/gradio_api/call/siklus` body `{"data": [request]}`
→ `{"event_id"}`, lalu `GET .../gradio_api/call/siklus/{event_id}` (SSE) sampai `event: complete`,
`data: [response]`. Header `Authorization: Bearer {AI_SERVICE_TOKEN}` (token layanan, atau token HF bila Space
privat — keputusan terbuka #3). Gagal/timeout = coba lagi siklus berikutnya.

## Jadwal (milik backend)
Cek tiap 5 menit; kota jalan bila siklus terakhir ≥ 60 menit lalu atau ada laporan `darurat` baru sejak siklus
terakhir. Kota dijalankan berurutan, bukan bersamaan (limit token Groq). Status `selesai` (vote) dan
`kedaluwarsa` (job 15 menit) dikerjakan backend, bukan repo ini.
