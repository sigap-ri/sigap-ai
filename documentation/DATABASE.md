# DATABASE.md: Sigap RI (Fase 1)

Spesifikasi database PostgreSQL untuk Sigap RI. Dokumen ini dipakai sebagai acuan oleh repo backend (NestJS) dan repo AI.

## Aturan untuk agent (Claude Code)

- **Sumber kebenaran skema = database yang sudah dimigrasi oleh repo backend.** Dokumen ini spesifikasinya. Kalau database asli beda dengan dokumen ini, ikuti database, lalu laporkan perbedaannya ke gue. Jangan diam-diam menyesuaikan.
- **Repo AI tidak membuat migration** dan tidak mengubah struktur tabel. Kalau pakai Prisma, ambil skema dengan `prisma db pull` dari database yang sudah ada.
- Tulis **hanya kolom yang jadi tanggung jawab repo ini** (lihat bagian "Siapa menulis apa"). Update kolom secara spesifik, jangan menimpa seluruh baris.
- Semua query baca data user wajib menyaring `deleted_at IS NULL`.
- Jangan simpan secret di kode. Koneksi lewat env `DATABASE_URL` (pakai SSL untuk database cloud).
- Bagian yang ditandai **SEMENTARA** belum disepakati tim. Tanya dulu sebelum mengandalkannya.

---

## Ringkasan tabel

| Tabel | Isi | Catatan |
|---|---|---|
| `users` | Akun user | Tidak anonim, `is_admin` cuma untuk 1 akun seed |
| `refresh_tokens` | Refresh token (hash) | 30 hari, rotasi tiap refresh |
| `device_tokens` | Token FCM per HP | Untuk notifikasi pribadi |
| `wilayah` | 5 kota DKI (seed) | Batas kota GeoJSON di `jsonb` |
| `user_wilayah_pantauan` | Kota yang dipantau user (1–5) | Dasar topic FCM `wilayah-{id}` |
| `reports` | **Laporan / post** dari satu user | Vote Benar/Tidak benar, komentar |
| `report_media` | Foto laporan (0–3) | WebP + thumbnail |
| `report_votes` | Vote Benar (1) / Tidak benar (-1) | 1 user 1 vote per laporan |
| `comments` | Komentar laporan | Balasan 1 tingkat, tanpa vote |
| `kejadian` | **Peristiwa nyata**, gabungan laporan oleh siklus AI | Sumber marker peta |
| `kejadian_votes` | Vote Masih terjadi (1) / Sudah beres (-1) | Dihitung dalam jendela 24 jam |
| `ai_summaries` | Hasil siklus AI per kota | Dibaca oleh `GET /api/ai/summary` |
| `notifications` | Notifikasi in-app per user | Juga dikirim lewat FCM |

**Laporan vs kejadian:** satu banjir yang dilaporkan 5 orang = 5 baris `reports` + 1 baris `kejadian`. `reports.kejadian_id` null sampai siklus AI menggabungkan laporan itu ke sebuah kejadian. Kalau tidak ada kejadian yang cocok, siklus AI membuat kejadian baru, jadi setiap laporan yang sudah diproses pasti punya `kejadian_id`.

---

## Relasi

```
users 1 ── 0..n  refresh_tokens, device_tokens, user_wilayah_pantauan,
                 reports, report_votes, comments, kejadian_votes, notifications
wilayah 1 ── 0..n  user_wilayah_pantauan, reports, kejadian, ai_summaries
kejadian 0..1 ── 1..n  reports            (reports.kejadian_id, null sebelum diproses)
kejadian 1 ── 0..n  kejadian_votes
reports 1 ── 0..n  report_media, report_votes, comments
comments 0..1 ── 0..n  comments           (balasan lewat parent_id)
notifications.report_id / kejadian_id     (opsional, tergantung tipe)
```

---

## DDL (PostgreSQL 13+)

Sudah dites di PostgreSQL 16: semua tabel terbentuk, query di bawah jalan, dan constraint menolak data yang salah.

```sql
-- Sigap RI — skema PostgreSQL Fase 1 (PostgreSQL 13+)

-- ---------- Enum ----------
-- SEMENTARA: daftar kategori, urgensi, dan risk_level belum disepakati tim.
CREATE TYPE kategori_laporan AS ENUM ('bencana', 'kecelakaan', 'kriminalitas', 'infrastruktur', 'kesehatan', 'lainnya');
-- Urutan penting: dari ringan ke berat. max(urgensi) dipakai untuk kejadian.urgensi_max.
CREATE TYPE urgensi_laporan AS ENUM ('rendah', 'sedang', 'tinggi', 'darurat');
CREATE TYPE risk_level AS ENUM ('rendah', 'sedang', 'tinggi');
-- Final:
CREATE TYPE status_kejadian AS ENUM ('aktif', 'selesai', 'kedaluwarsa');
CREATE TYPE tipe_notifikasi AS ENUM ('ringkasan_kota', 'komentar', 'jadi_marker', 'selesai', 'kedaluwarsa');

-- ---------- Akun ----------
CREATE TABLE users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  nama          varchar(100) NOT NULL,
  email         varchar(255) NOT NULL UNIQUE,
  password_hash varchar(255) NOT NULL,              -- bcrypt, tidak pernah teks biasa
  foto_url      text,
  is_admin      boolean NOT NULL DEFAULT false,      -- cuma 1 akun admin hasil seed
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE refresh_tokens (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash varchar(255) NOT NULL UNIQUE,           -- hash dari refresh token, rotasi tiap refresh
  expires_at timestamptz NOT NULL,                   -- 30 hari
  revoked_at timestamptz
);
CREATE INDEX refresh_tokens_user_idx ON refresh_tokens (user_id);

CREATE TABLE device_tokens (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  fcm_token    text NOT NULL UNIQUE,
  device_model varchar(100),
  updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX device_tokens_user_idx ON device_tokens (user_id);

-- ---------- Wilayah ----------
CREATE TABLE wilayah (
  id         smallint PRIMARY KEY CHECK (id BETWEEN 1 AND 5),
  nama       varchar(50) NOT NULL UNIQUE,
  boundary   jsonb NOT NULL,                         -- GeoJSON geometry (Polygon / MultiPolygon), dicek pakai turf
  center_lat double precision NOT NULL,
  center_lng double precision NOT NULL
);

CREATE TABLE user_wilayah_pantauan (
  user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  wilayah_id smallint NOT NULL REFERENCES wilayah(id),
  PRIMARY KEY (user_id, wilayah_id)                  -- 1–5 kota per user, dicek di aplikasi
);
CREATE INDEX uwp_wilayah_idx ON user_wilayah_pantauan (wilayah_id);

-- ---------- Kejadian (dibuat siklus AI) ----------
CREATE TABLE kejadian (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  wilayah_id      smallint NOT NULL REFERENCES wilayah(id),
  kategori        kategori_laporan NOT NULL,
  judul           varchar(150),                      -- dari LLM, null kalau LLM belum/gagal
  lat             double precision NOT NULL,         -- rata-rata titik laporan anggota
  lng             double precision NOT NULL,
  status          status_kejadian NOT NULL DEFAULT 'aktif',
  urgensi_max     urgensi_laporan NOT NULL,
  is_marker       boolean NOT NULL DEFAULT false,
  pendukung_unik  integer NOT NULL DEFAULT 0 CHECK (pendukung_unik >= 0),
  penyangkal_unik integer NOT NULL DEFAULT 0 CHECK (penyangkal_unik >= 0),
  jumlah_laporan  integer NOT NULL DEFAULT 0 CHECK (jumlah_laporan >= 0),
  embedding       double precision[] NOT NULL CHECK (array_length(embedding, 1) = 384),  -- rata-rata embedding anggota
  kronologi       jsonb,                             -- lihat bagian "Bentuk jsonb"
  berakhir_at     timestamptz NOT NULL,              -- aktivitas terakhir + 3 hari
  selesai_at      timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'selesai' OR selesai_at IS NOT NULL)
);
CREATE INDEX kejadian_wilayah_status_idx ON kejadian (wilayah_id, status);
CREATE INDEX kejadian_status_berakhir_idx ON kejadian (status, berakhir_at);

-- ---------- Laporan (post) ----------
CREATE TABLE reports (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id           uuid NOT NULL REFERENCES users(id),
  wilayah_id        smallint NOT NULL REFERENCES wilayah(id),     -- dari GPS saat laporan dibuat
  kejadian_id       uuid REFERENCES kejadian(id) ON DELETE SET NULL, -- null sampai diproses siklus AI
  kategori          kategori_laporan NOT NULL,       -- dikunci setelah dibuat
  urgensi           urgensi_laporan NOT NULL,
  deskripsi         text NOT NULL CHECK (length(trim(deskripsi)) > 0),
  alamat            varchar(255),
  lat               double precision NOT NULL CHECK (lat BETWEEN -90 AND 90),     -- dikunci
  lng               double precision NOT NULL CHECK (lng BETWEEN -180 AND 180),   -- dikunci
  accuracy_m        real NOT NULL CHECK (accuracy_m >= 0),                         -- aplikasi menolak > 100
  benar_count       integer NOT NULL DEFAULT 0 CHECK (benar_count >= 0),
  tidak_benar_count integer NOT NULL DEFAULT 0 CHECK (tidak_benar_count >= 0),
  comment_count     integer NOT NULL DEFAULT 0 CHECK (comment_count >= 0),
  is_diragukan      boolean NOT NULL DEFAULT false,  -- tidak_benar_count >= 3 AND tidak_benar_count > benar_count
  is_relevan        boolean,                         -- dari LLM, null = belum dinilai
  embedding         double precision[] CHECK (embedding IS NULL OR array_length(embedding, 1) = 384),
  edited_at         timestamptz,
  deleted_at        timestamptz,                     -- soft delete
  created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX reports_feed_idx     ON reports (wilayah_id, created_at DESC);
CREATE INDEX reports_kejadian_idx ON reports (kejadian_id);
CREATE INDEX reports_user_idx     ON reports (user_id, created_at DESC);
-- Antrian siklus AI: laporan yang belum diproses
CREATE INDEX reports_ai_queue_idx ON reports (wilayah_id, created_at)
  WHERE kejadian_id IS NULL AND deleted_at IS NULL AND is_diragukan = false;

CREATE TABLE report_media (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  report_id  uuid NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  url        text NOT NULL,
  thumb_url  text,
  size_kb    integer NOT NULL CHECK (size_kb > 0),   -- maks 2 MB dan 3 foto per laporan, dicek di aplikasi
  created_at timestamptz NOT NULL DEFAULT now()      -- untuk urutan foto
);
CREATE INDEX report_media_report_idx ON report_media (report_id, created_at);

CREATE TABLE report_votes (
  report_id  uuid NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  value      smallint NOT NULL CHECK (value IN (-1, 1)),   -- 1 benar, -1 tidak benar; batal = baris dihapus
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (report_id, user_id)
);

CREATE TABLE comments (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  report_id  uuid NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  user_id    uuid NOT NULL REFERENCES users(id),
  parent_id  uuid REFERENCES comments(id),           -- balasan cuma 1 tingkat, dicek di aplikasi
  body       text NOT NULL CHECK (length(trim(body)) > 0),
  deleted_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX comments_report_idx ON comments (report_id, created_at);
CREATE INDEX comments_parent_idx ON comments (parent_id);

CREATE TABLE kejadian_votes (
  kejadian_id uuid NOT NULL REFERENCES kejadian(id) ON DELETE CASCADE,
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  value       smallint NOT NULL CHECK (value IN (-1, 1)),  -- 1 masih terjadi, -1 sudah beres; batal = baris dihapus
  updated_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (kejadian_id, user_id)
);
CREATE INDEX kejadian_votes_window_idx ON kejadian_votes (kejadian_id, updated_at);

-- ---------- AI & notifikasi ----------
CREATE TABLE ai_summaries (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  wilayah_id   smallint NOT NULL REFERENCES wilayah(id),
  siklus_at    timestamptz NOT NULL DEFAULT now(),
  risk_level   risk_level,                           -- null kalau LLM gagal
  content      jsonb NOT NULL DEFAULT '{}'::jsonb,   -- lihat bagian "Bentuk jsonb"
  ai_available boolean NOT NULL
);
CREATE INDEX ai_summaries_latest_idx ON ai_summaries (wilayah_id, siklus_at DESC);

CREATE TABLE notifications (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  tipe        tipe_notifikasi NOT NULL,
  judul       varchar(150) NOT NULL,
  report_id   uuid REFERENCES reports(id) ON DELETE SET NULL,
  kejadian_id uuid REFERENCES kejadian(id) ON DELETE SET NULL,
  is_read     boolean NOT NULL DEFAULT false,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notifications_unread_idx ON notifications (user_id, is_read);
CREATE INDEX notifications_list_idx   ON notifications (user_id, created_at DESC);
```

### Seed

- `wilayah`: `1 Jakarta Pusat`, `2 Jakarta Utara`, `3 Jakarta Selatan`, `4 Jakarta Barat`, `5 Jakarta Timur`. `boundary` diisi dari file GeoJSON batas kota. Kepulauan Seribu tidak termasuk.
- `users`: 1 akun admin (`is_admin = true`). Password di-hash bcrypt, ambil dari env saat seed.

---

## Bentuk kolom jsonb

**`wilayah.boundary`**: GeoJSON geometry, koordinat urutan `[lng, lat]`.
```json
{ "type": "MultiPolygon", "coordinates": [[[[106.80, -6.20], [106.85, -6.20], [106.85, -6.25], [106.80, -6.20]]]] }
```

**`kejadian.kronologi`**: urutan waktu, dibuat LLM. `waktu` disimpan ISO 8601; backend memformatnya jadi `HH:mm` di response API.
```json
[
  { "waktu": "2026-10-08T07:10:00+07:00", "ringkasan": "Banjir 40 cm, mobil tidak bisa lewat", "report_ids": ["<uuid>"] }
]
```

**`ai_summaries.content`**: snapshot hasil siklus untuk satu kota.
```json
{
  "rekomendasi": "Hindari Jl. Kemang Raya, pakai jalur alternatif",
  "kejadian": [
    { "kejadian_id": "<uuid>", "judul": "Banjir di Jl. Kemang Raya", "status": "aktif",
      "kronologi": [ { "waktu": "2026-10-08T07:10:00+07:00", "ringkasan": "Banjir 40 cm", "report_ids": ["<uuid>"] } ] }
  ]
}
```

---

## Aturan data

**Laporan:**
- `wilayah_id` ditentukan dari GPS saat dibuat (point-in-polygon terhadap `wilayah.boundary`). Di luar 5 kota → ditolak.
- `kategori`, `lat`, dan `lng` dikunci setelah dibuat. `deskripsi`, `urgensi`, `alamat`, dan foto boleh diubah, lalu isi `edited_at`.
- `accuracy_m` maksimal 100. Maksimal 5 laporan per jam per user.
- Hapus = isi `deleted_at`.

**Vote laporan:**
- Insert/update/delete baris `report_votes` dan update `benar_count` / `tidak_benar_count` dilakukan **dalam satu transaksi**.
- Vote batal = baris dihapus.
- Setelah itu hitung ulang `is_diragukan = tidak_benar_count >= 3 AND tidak_benar_count > benar_count`.
- Laporan diragukan tidak ikut diproses siklus AI.

**Komentar:**
- `comments` dan `reports.comment_count` diupdate dalam satu transaksi.
- `parent_id` harus menunjuk komentar utama (yang `parent_id`-nya null).

**Kejadian:**
- Laporan digabung ke kejadian kalau semua syarat ini terpenuhi:
  - kategori sama
  - jarak ≤ 500 m (haversine)
  - kejadian masih `aktif`
  - cosine(embedding laporan, embedding kejadian) ≥ `AI_MERGE_THRESHOLD` (default 0.90)
- Setiap ada laporan baru masuk, update kolom-kolom ini:
  - `embedding`: rata-rata embedding laporan anggota
  - `lat`, `lng`: rata-rata titik laporan anggota
  - `jumlah_laporan`
  - `urgensi_max` = `max(urgensi)`. Enum urutannya dari ringan ke berat, jadi `max()` langsung jalan.
  - `berakhir_at = now() + 3 hari`
- Vote "masih terjadi" juga memperpanjang `berakhir_at = now() + 3 hari`.
- `is_marker` aturannya:
  - ada laporan dengan `is_relevan = true`, **dan**
  - `pendukung_unik ≥ 3` (≥ 2 kalau `urgensi_max = 'darurat'`), **dan**
  - `pendukung_unik > penyangkal_unik`.
- Jadi `selesai` kalau `sudah_beres_24j ≥ 3` dan lebih banyak dari `masih_terjadi_24j`. Isi `selesai_at`.
- Jadi `kedaluwarsa` kalau masih `aktif` dan `berakhir_at <= now()`.
- Laporan baru setelah kejadian selesai → kejadian baru.

**Peta:** tampilkan kejadian `is_marker` yang `aktif` dan belum lewat `berakhir_at`, atau yang `selesai` kurang dari 1 hari (label "Sudah diatasi").

**Notifikasi:**
- `ringkasan_kota`: 1 baris per user yang memantau kota itu (`user_wilayah_pantauan`) + push ke topic `wilayah-{id}`.
- `jadi_marker`: ke pelapor waktu `is_marker` berubah false → true.
- `selesai` / `kedaluwarsa`: ke pelapor di kejadian itu.
- `komentar`: ke pemilik laporan.
- Semua nilai di payload data FCM harus string.

---

## Query penting

```sql
-- 1. Antrian siklus AI per kota (pakai index parsial reports_ai_queue_idx)
SELECT id, user_id, kategori, urgensi, deskripsi, lat, lng, embedding
FROM reports
WHERE wilayah_id = $1 AND kejadian_id IS NULL AND deleted_at IS NULL AND is_diragukan = false
ORDER BY created_at;

-- 2. Kandidat kejadian untuk merge: saring kasar pakai kotak ±500 m,
--    lalu hitung haversine + cosine di kode. 0.0045° lat ≈ 500 m.
SELECT id, lat, lng, embedding
FROM kejadian
WHERE wilayah_id = $1 AND status = 'aktif' AND kategori = $2
  AND lat BETWEEN $3 - 0.0045 AND $3 + 0.0045
  AND lng BETWEEN $4 - 0.0046 AND $4 + 0.0046;

-- 3. Pendukung & penyangkal unik satu kejadian (1 user dihitung sekali per sisi)
WITH r AS (
  SELECT id, user_id FROM reports
  WHERE kejadian_id = $1 AND deleted_at IS NULL AND is_diragukan = false
),
pendukung AS (
  SELECT user_id FROM r
  UNION
  SELECT v.user_id FROM report_votes v JOIN r ON r.id = v.report_id WHERE v.value = 1
),
penyangkal AS (
  SELECT DISTINCT v.user_id FROM report_votes v JOIN r ON r.id = v.report_id WHERE v.value = -1
)
SELECT (SELECT count(*) FROM pendukung)  AS pendukung_unik,
       (SELECT count(*) FROM penyangkal) AS penyangkal_unik;

-- 4. Vote kejadian dalam 24 jam (pakai index kejadian_votes_window_idx)
SELECT count(*) FILTER (WHERE value = 1)  AS masih_terjadi_24j,
       count(*) FILTER (WHERE value = -1) AS sudah_beres_24j
FROM kejadian_votes
WHERE kejadian_id = $1 AND updated_at > now() - interval '24 hours';

-- 5. Marker di peta dalam bbox
SELECT id, lng, lat, judul, kategori, status, jumlah_laporan
FROM kejadian
WHERE is_marker
  AND lng BETWEEN $1 AND $3 AND lat BETWEEN $2 AND $4
  AND ((status = 'aktif' AND berakhir_at > now())
    OR (status = 'selesai' AND selesai_at > now() - interval '1 day'));

-- 6. Job status: kedaluwarsa
UPDATE kejadian SET status = 'kedaluwarsa', updated_at = now()
WHERE status = 'aktif' AND berakhir_at <= now()
RETURNING id;

-- 7. Siklus AI update kolom miliknya tanpa menimpa status yang diubah backend
UPDATE kejadian
SET judul = $2, kronologi = $3, pendukung_unik = $4, penyangkal_unik = $5,
    is_marker = $6, updated_at = now()
WHERE id = $1 AND status = 'aktif'
RETURNING id;

-- 8. Ringkasan terakhir per kota
SELECT * FROM ai_summaries WHERE wilayah_id = $1 ORDER BY siklus_at DESC LIMIT 1;
```

Catatan query 3: user yang muncul di dua sisi (misalnya melapor di satu laporan tapi vote Tidak benar di laporan lain) saat ini terhitung di kedua sisi. Aturan finalnya belum diputuskan.

---

## Siapa menulis apa

Repo backend (NestJS) dan repo AI terpisah. Dokumen ini mengasumsikan repo AI terhubung langsung ke database yang sama.

| Tabel / kolom | Backend | Siklus AI | Job status |
|---|---|---|---|
| `users`, `refresh_tokens`, `device_tokens`, `user_wilayah_pantauan`, `wilayah` | tulis | baca | – |
| `reports`: semua kolom kecuali yang di bawah | tulis | baca | – |
| `reports.embedding`, `reports.kejadian_id`, `reports.is_relevan` | – | tulis | – |
| `report_media`, `report_votes`, `comments` | tulis | baca `report_votes` | – |
| `kejadian`: insert, `judul`, `lat`, `lng`, `embedding`, `kronologi`, `jumlah_laporan`, `urgensi_max`, `pendukung_unik`, `penyangkal_unik`, `is_marker` | baca | tulis | – |
| `kejadian.berakhir_at` | perpanjang saat vote "masih terjadi" | perpanjang saat laporan baru masuk | baca |
| `kejadian.status`, `kejadian.selesai_at` | tulis (cek selesai saat vote) | baca | tulis |
| `kejadian_votes` | tulis | – | baca |
| `ai_summaries` | baca | tulis | – |
| `notifications` | tulis (`komentar`) | tulis (`ringkasan_kota`, `jadi_marker`) | tulis (`selesai`, `kedaluwarsa`) |

- `reports.embedding` diisi oleh siklus AI kalau masih null, jadi backend tidak perlu memuat model embedding.
- Update `kejadian` dari dua repo harus pakai transaksi dan kondisi `WHERE status = 'aktif'` (query 7), supaya status yang baru diubah backend tidak tertimpa.
- Job status jalan tiap 15 menit. Repo mana yang menjalankannya belum diputuskan, yang penting cuma satu tempat.

---

## Perbedaan dari ERD draw.io

Semua berupa tambahan atau penegasan, tidak ada kolom yang dihapus:
- **Kolom baru:** `kejadian.created_at` dan `report_media.created_at` (untuk urutan foto).
- **Constraint baru:**
  - `refresh_tokens.token_hash` dibuat `UNIQUE`.
  - CHECK untuk `value` vote (cuma -1 atau 1), panjang embedding 384, `wilayah.id` 1–5, dan `selesai_at` wajib terisi kalau status `selesai`.
- **Nullable:** `ai_summaries.risk_level` boleh null kalau LLM gagal.
- **Index tambahan:** `reports_user_idx`, `reports_ai_queue_idx`, `kejadian_status_berakhir_idx`, `comments_*`, `report_media_report_idx`, `uwp_wilayah_idx`, `ai_summaries_latest_idx`, `notifications_list_idx`.

---

## Belum diputuskan

1. **Tipe ID:**
   - Dokumen ini pakai `uuid` (sama dengan ERD), sedangkan contoh di API doc pakai angka.
   - Kalau tim pilih angka, ganti semua `uuid ... DEFAULT gen_random_uuid()` jadi `bigint GENERATED ALWAYS AS IDENTITY`, dan semua FK `uuid` jadi `bigint`.
2. **Isi enum** `kategori_laporan`, `urgensi_laporan`, dan `risk_level` (SEMENTARA).
3. **Cara repo AI mengakses database:** langsung (asumsi dokumen ini) atau lewat endpoint internal backend.
4. **Aturan user di dua sisi** untuk pendukung/penyangkal (query 3).
5. **Repo yang menjalankan job status** 15 menit.
