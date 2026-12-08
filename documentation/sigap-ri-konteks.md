# Sigap RI: Konteks Proyek Fase 1

> Rangkuman semua keputusan desain sampai 1 Desember 2026. Tempel file ini di awal chat baru supaya gak perlu jelasin ulang dari nol.
> Kalau ada yang bertentangan dengan dokumen lama (API doc versi awal tim, review doc), **file ini yang dipakai**.

---

## 1. Gambaran singkat

| | |
|---|---|
| Proyek | **Sigap RI**: forum laporan kejadian warga ala Reddit/Threads khusus DKI Jakarta. Laporan dari banyak warga dikelompokkan AI jadi "kejadian", lalu ditampilkan sebagai marker di peta. |
| Tim | Kelompok 1, mata kuliah Mobile Technology Solution (MTS), BINUS. Dosen: Muhamad Keenan Ario |
| Android | Kotlin + layout XML (View system), Material 3 |
| Backend | NestJS (REST API sendiri) + Prisma |
| Database | PostgreSQL di cloud |
| AI | Embedding lokal di Nest (Transformers.js) + LLM lewat Hugging Face router |
| Peta | MapLibre Android + tile OpenFreeMap (gratis, tanpa API key) |
| Notifikasi | Firebase Cloud Messaging (FCM). Firebase cuma dipakai untuk push, bukan database |
| Cakupan | 5 kota administrasi DKI Jakarta. Kepulauan Seribu tidak termasuk |
| SDG | Utama SDG 11.5 (kurangi dampak bencana di kota). Dari daftar contoh di slide: SDG 3 (target 3.6 kecelakaan lalu lintas, 3.d peringatan dini risiko kesehatan) |
| Fase | Fase 1 = fokus ke fitur inti. Integrasi BMKG ditunda ke fase production |

---

## 2. Ketentuan tugas (slide Week 13)

**Syarat umum:**
- Wajib consume API (publik atau privat). Firebase/Supabase **tidak dihitung** sebagai API, jadi API utamanya adalah REST API NestJS kita sendiri.
- Data tampil dan dikelola secara dinamis.
- Pakai cloud database (MySQL, Postgre, Supabase, atau Firebase).
- Interaksi user ditangani dengan benar.

**Syarat teknis:**
- Bahasa Kotlin. Slide mengizinkan XML atau Compose, tapi materi kuliah fokus XML (lihat bagian 3).
- Struktur folder dan arsitektur jelas, separation of concern wajib.
- Ikut Material UI guideline.

**Deliverable:** slide presentasi, video demo, source code (zip/drive/git), file export data (kalau ada), laporan akhir PDF (pendahuluan, justifikasi SDG, ringkasan fitur, screenshot, tantangan & pembelajaran).

**Rubrik:**

| Aspek | Poin |
|---|---|
| Multiple View & Navigation | 25 |
| API Integration | 25 |
| Data Handling | 20 |
| SDG Alignment & Explanation | 10 |
| Documentation & Code Quality | 10 |
| Presentation & Demo Video | 10 |

---

## 3. Aturan coding Android (dari `MATERI_MTS.md`)

Materi punya 3 tingkat sumber kode:
- **T1**: ada di slide, pakai polanya apa adanya.
- **T2**: mirip/lanjutan materi. Tandai di kode dengan `// [T2] mirip: <topik>`.
- **T3**: di luar materi, hanya kalau T1/T2 gak cukup. Tandai `// [T3] di luar materi: <alasan>` dan siapkan justifikasinya buat presentasi.

**Aturan keras:**
- Kotlin, bukan Java.
- UI pakai layout XML. **Compose = T3, jangan dipakai.**
- Template *Empty Views Activity*, minSdk 29, Gradle Kotlin DSL (`build.gradle.kts`).
- Network, database, dan I/O berat jangan di main thread.
- Setiap permission dideklarasikan di Manifest dan diminta pakai `registerForActivityResult`.
- API key/secret jangan ditaruh di source code. Pakai `local.properties`.
- Kredensial server FCM (service account) **tidak boleh** ada di aplikasi Android.
- Password user tidak boleh disimpan sebagai teks biasa (di server di-hash bcrypt).

**Pilihan yang dipakai Sigap RI dan tier-nya:**

| Kebutuhan | Dipakai | Tier |
|---|---|---|
| Layar | Activity + Fragment + layout XML | T1 |
| Navigasi utama | Fragment + `BottomNavigationView` | T1 |
| List | RecyclerView + Adapter, load-more manual (tanpa Paging 3) | T1 / T2 |
| Aksi item | Popup menu, dialog konfirmasi | T1 |
| Pengaturan | `PreferenceFragmentCompat` | T1 |
| REST API | Retrofit + Gson (`@SerializedName`) + `Call.enqueue` | T1 |
| Header token & refresh | OkHttp Interceptor + Authenticator | T2 |
| Upload foto | Retrofit `@Multipart` | T2 |
| Sesi login | `SessionManager` di atas SharedPreferences | T1 |
| Cache feed & draft laporan | Room | T1 |
| Kirim draft saat online | WorkManager (`DraftUploadWorker`) | T1 |
| Lokasi | `FusedLocationProviderClient` + cek `Location.isMock()` | T2 |
| Ambil foto | `PickVisualMedia` / `TakePicture` (Activity Result API) | T2 |
| Notifikasi server | `FirebaseMessagingService`, NotificationChannel, izin `POST_NOTIFICATIONS` | T1 / T2 |
| Tombol vote | `MaterialButtonToggleGroup` | T2 |
| Peta | **MapLibre** (`MapView` di XML) | **T3**, perlu justifikasi. Maps SDK (T1) diganti karena tim minta alternatif yang lebih ringan. OpenFreeMap gratis tanpa API key |
| Load gambar dari URL | Glide / Coil | **T3**, perlu justifikasi |
| Dependency injection | Tanpa Hilt, inisialisasi manual (ServiceLocator/singleton) | n/a |
| ViewModel | Opsional (T2). Logic di Activity masih diterima materi | T2 |

---

## 4. Konsep inti: Laporan vs Kejadian

Ini dua tabel yang berbeda karena menjawab pertanyaan yang berbeda.

| | **Laporan (`reports`)** | **Kejadian (`kejadian`)** |
|---|---|---|
| Apa | Post satu orang: apa yang dia lihat, foto, lokasi GPS-nya | Peristiwa nyata di lapangan, gabungan beberapa laporan |
| Dibuat oleh | User, lewat `POST /api/reports` | Siklus AI di Nest, otomatis |
| Tempat tampil | Feed forum, detail laporan, profil | Marker di peta, detail kejadian, ringkasan AI |
| Vote | **Benar / Tidak benar** = "post ini bisa dipercaya?" | **Masih terjadi / Sudah beres** = "peristiwanya masih berlangsung?" |
| Isi khas | deskripsi, foto, akurasi GPS, komentar | judul & kronologi dari LLM, pendukung unik, status, masa berlaku marker |
| Siklus hidup | Ada sampai dihapus pemiliknya (soft delete) | aktif → selesai / kedaluwarsa |

**Contoh:** banjir di Jl. Kemang Raya dilaporkan 5 orang. Hasilnya 5 baris `reports` dan 1 baris `kejadian`. Peta cuma menampilkan 1 marker. Vote "sudah beres" juga terkumpul di 1 tempat, gak kepecah ke 5 post.

**Relasi:** satu kejadian punya 1 sampai banyak laporan. Satu laporan masuk ke 0 atau 1 kejadian. `reports.kejadian_id` null sampai siklus AI menggabungkannya.

**Kenapa gak satu tabel** (misalnya laporan pertama jadi "induk"): laporan induk bisa diedit, dihapus, atau jadi diragukan oleh pemiliknya, sehingga status peristiwa ikut bergantung ke satu orang. Vote status juga jadi tersebar di banyak post.

Analoginya kayak Waze: banyak pengguna lapor kecelakaan di titik yang sama, tapi yang muncul cuma satu ikon. Ikon itu juga bisa ditanya "masih ada?".

---

## 5. Aturan bisnis

### 5.1 Wilayah
- 5 kota, di-seed dengan id tetap: **1 Jakarta Pusat, 2 Jakarta Utara, 3 Jakarta Selatan, 4 Jakarta Barat, 5 Jakarta Timur**.
- Wilayah sebuah laporan ditentukan dari **GPS saat laporan dibuat**, bukan dari alamat atau data waktu daftar. Nest mengecek titik terhadap batas kota (point-in-polygon pakai turf).
- Titik di luar 5 kota ditolak dengan kode `OUTSIDE_JAKARTA`.
- Tidak ada level kecamatan.

### 5.2 Akun & profil
- Tidak anonim dan tidak ada sistem nama samaran. Laporan tampil dengan nama dan foto profil yang diisi bebas oleh user (`nama`, `foto_url`).
- Tidak ada role selain `is_admin`. Hanya 1 akun admin hasil seed. Admin boleh menghapus laporan dan komentar siapa pun.
- Kota pantauan: user memilih 1–5 kota. Dipakai untuk subscribe topic FCM dan filter.
- JWT berlaku 1 jam. Refresh token 30 hari dengan rotasi, disimpan dalam bentuk hash.

### 5.3 Laporan (post)
- **Buat:** multipart, foto 0–3 (maks 2 MB per foto, dikompres ke WebP + thumbnail). Akurasi GPS harus ≤ 100 m (`GPS_INACCURATE`). Android mengecek lokasi palsu pakai `Location.isMock()`. Batas 5 laporan per jam per user (`RATE_LIMITED`). Embedding dihitung saat laporan dibuat.
- **Edit:** deskripsi, urgensi, alamat, dan foto boleh diubah. **Kategori dan lokasi dikunci** (`FIELD_LOCKED`). `edited_at` diisi.
- **Hapus:** soft delete (`deleted_at`). Pemilik atau admin.
- **Offline:** laporan yang gagal kirim disimpan sebagai draft di Room, lalu dikirim ulang oleh WorkManager.

### 5.4 Vote laporan: Benar / Tidak benar
- Satu endpoint `PUT /api/reports/:id/vote` dengan `value` 1 (benar), -1 (tidak benar), atau 0 (batal).
- Tidak bisa vote laporan sendiri (`OWN_REPORT`). Satu user satu vote per laporan.
- Laporan jadi **diragukan** kalau `tidak_benar ≥ 3` **dan** lebih banyak dari `benar`.
- Laporan diragukan **tidak ikut** dihitung di siklus AI.

### 5.5 Kejadian & syarat jadi marker
- Kejadian dibentuk siklus AI dari laporan yang tidak diragukan.
- **Laporan baru digabung ke kejadian yang sudah ada** kalau kategori sama, jarak ≤ 500 m, kejadiannya masih aktif, dan cosine similarity ≥ 0.90. Angka 0.90 perlu dikalibrasi pakai 30–50 pasangan contoh, karena skor e5 cenderung menumpuk di 0.7–1.0. Kalau tidak ada yang cocok, dibuat kejadian baru.
- **Kejadian jadi marker** kalau:
  - LLM menilai laporannya relevan (kejadian nyata, bukan spam/curhat), **dan**
  - pendukung unik ≥ 3 (urgensi darurat: ≥ 2), **dan**
  - pendukung unik lebih banyak dari penyangkal unik.
- **Pendukung unik** = user berbeda yang membuat laporan di kejadian itu atau vote Benar di salah satu laporannya. **Penyangkal unik** = user berbeda yang vote Tidak benar. Satu user dihitung sekali.
- Keputusan marker dihitung di kode, bukan oleh LLM. LLM hanya memberi penilaian relevan, judul, dan kronologi.
- AI menentukan **apa** yang jadi marker. Marker mana yang tampil di tiap level zoom diurus **clustering MapLibre** di Android, bukan AI.

### 5.6 Vote kejadian: Masih terjadi / Sudah beres
- `PUT /api/kejadian/:id/vote` dengan `value` 1 (masih terjadi), -1 (sudah beres), atau 0 (batal).
- Yang dihitung hanya vote dalam **24 jam terakhir** (berdasarkan `updated_at`).
- Kejadian jadi **selesai** kalau `sudah_beres_24j ≥ 3` **dan** lebih banyak dari `masih_terjadi_24j`.
- Status dicek setiap kali ada vote masuk (query COUNT dengan index, jadi ringan). Job tiap 15 menit mengecek ulang, karena vote lama keluar dari jendela 24 jam tanpa ada vote baru.
- Vote ke kejadian yang sudah selesai/kedaluwarsa ditolak (`KEJADIAN_CLOSED`).

### 5.7 Siklus hidup marker

| Status | Arti | Tampil di peta |
|---|---|---|
| `aktif` | Sedang berlangsung | Ya, selama `berakhir_at` belum lewat |
| `selesai` | Mayoritas bilang sudah beres | Tampil sebagai "Sudah diatasi" selama 1 hari sejak `selesai_at` |
| `kedaluwarsa` | Tidak ada aktivitas 3 hari | Tidak |

- `berakhir_at` = aktivitas terakhir + 3 hari. Yang dihitung aktivitas: laporan baru masuk ke kejadian itu, atau vote "masih terjadi".
- Laporan baru setelah kejadian selesai akan membuat **kejadian baru**, jadi riwayat yang lama tetap utuh.

### 5.8 Komentar
- Fase 1 **tanpa vote komentar**.
- Balasan cuma 1 tingkat (`parent_id` harus komentar utama).
- Soft delete. Pemilik atau admin bisa menghapus.
- Komentar baru mengirim notifikasi ke pemilik laporan.

### 5.9 Notifikasi
- Tidak pakai foreground service. Ringkasan AI dikirim sebagai push setiap siklus.
- **Topic FCM per kota:** `wilayah-{id}`. Android subscribe sesuai kota pantauan.
- **Token per HP** untuk notifikasi pribadi (`device_tokens`).
- Tipe: `ringkasan_kota` (ke topic kota), `komentar`, `jadi_marker`, `selesai`, `kedaluwarsa` (ke pelapor terkait).
- Disimpan juga di tabel `notifications` untuk daftar notifikasi di aplikasi.
- Semua nilai di payload data FCM harus string.

---

## 6. Siklus AI (jalan di Nest)

Dijalankan per kota pakai `@Cron` (@nestjs/schedule):
- Normalnya tiap **60 menit**.
- Kalau ada laporan **darurat**, siklus kota itu dijalankan **5 menit** kemudian.
- Kota yang tidak punya data baru dilewati.

Urutannya:
1. **Ambil laporan baru** di kota itu yang tidak diragukan.
2. **Embedding:** Transformers.js, model `Xenova/multilingual-e5-small` (384 dimensi). Teks diberi awalan `"query: "`. Jalan lokal di Nest, tanpa panggil API.
3. **Gabung ke kejadian** (aturan di 5.5) atau buat kejadian baru. Embedding kejadian = rata-rata embedding laporan anggotanya.
4. **LLM** lewat Hugging Face router `https://router.huggingface.co/v1` (kompatibel OpenAI). LLM menilai relevan atau tidak, lalu membuat judul dan kronologi. Token HF hanya ada di env server.
5. **Hitung marker** di kode: pendukung/penyangkal unik dan syarat di 5.5.
6. **Simpan ringkasan** ke `ai_summaries` (risk_level, daftar kejadian + kronologi, rekomendasi).
7. **Kirim push** FCM ke topic `wilayah-{id}`, plus notifikasi `jadi_marker` ke pelapor terkait.

Kalau LLM gagal, siklus tetap lanjut tanpa kronologi baru (`ai_available = false`).

Kredit HF sempat dicek: free sekitar $0.10/bulan, PRO sekitar $2/bulan. Cek ulang sebelum demo.

Tidak ada endpoint untuk cek duplikat, gabung laporan, atau penentuan marker. Semuanya jalan otomatis di siklus ini.

---

## 7. Pembagian kerja Nest vs Kotlin

**Tiga alur yang murni di Nest** (tidak ada layar Kotlin-nya):
1. Siklus AI (bagian 6).
2. Job status kejadian tiap 15 menit: cek ulang selesai dan set kedaluwarsa.
3. Kirim push FCM (firebase-admin).

**Selain itu**, setiap fitur punya dua sisi: Nest menyediakan endpoint dan aturan bisnisnya, Kotlin menyediakan layar yang memanggil endpoint tersebut. Validasi penting (GPS, kota, kunci field, kepemilikan, rate limit) **wajib di Nest**. Android boleh validasi duluan, tapi cuma untuk UX.

**Layar Android:**
- Auth: `LoginActivity`, `RegisterActivity`, `PilihKotaActivity`
- Bottom nav: `FeedFragment` (+ daftar "Di sekitarmu"), `MapFragment`, `SummaryFragment`, `ProfileFragment`
- Detail & form: `ReportDetailActivity` (+ komentar), `CreateReportActivity`, `EditReportActivity`, `KejadianDetailActivity`, `EditProfileActivity`, `NotificationActivity`, Settings (`PreferenceFragmentCompat`)
- Latar: `FirebaseMessagingService`, `DraftUploadWorker`

**Struktur Android (clean architecture sederhana):**
- `data/remote`: Retrofit API, DTO, interceptor
- `data/local`: Room, SessionManager
- `data/repository`
- `ui/<fitur>`: Activity/Fragment/Adapter
- `util`

---

## 8. Stack teknis

**NestJS:**
- Prisma + PostgreSQL. DTO pakai class-validator.
- Guard: `JwtAuthGuard`, `OwnerOrAdminGuard`.
- Global response interceptor dan exception filter supaya format response seragam.
- Upload: Multer `FilesInterceptor` + sharp (WebP) ke Supabase Storage atau Cloudinary (belum dipilih).
- Library lain: @nestjs/schedule (cron), @nestjs/throttler (rate limit), @turf/boolean-point-in-polygon, firebase-admin, Transformers.js, bcrypt, JWT.
- Modul: auth, me/users, wilayah, reports (+ media, vote), comments, kejadian (+ vote, map), ai, notifications/devices, storage, scheduler.

**Android:** lihat tabel di bagian 3.

**Peta:**
- MapLibre + OpenFreeMap. Cluster bawaan lewat `GeoJsonSource`.
- Koordinat GeoJSON urutannya **[lng, lat]**.
- Alternatif yang ditolak: osmdroid (sudah diarsipkan), Leaflet (butuh WebView), Google Maps SDK (tim mau hindari).

---

## 9. Kontrak API

**Dasar:**
- Base URL `https://api.sigapri.id`.
- Auth: `Authorization: Bearer <JWT>`.
- Format JSON UTF-8. Prefix path `/api`.

**Format response:**
- Sukses: `{ "msg": "...", "data": ..., "meta": {...}? }`. `meta` untuk paging: `page, limit, total, has_next`. Daftar notifikasi menambahkan `unread_count`.
- Gagal: `{ "msg": "...", "code": "...", "errors": [...]? }`.

**Kode error:** `UNAUTHORIZED`, `NOT_OWNER`, `OWN_REPORT`, `NOT_FOUND`, `EMAIL_TAKEN`, `KEJADIAN_CLOSED`, `FILE_TOO_LARGE`, `VALIDATION_ERROR`, `GPS_INACCURATE`, `OUTSIDE_JAKARTA`, `FIELD_LOCKED`, `MEDIA_LIMIT`, `RATE_LIMITED`, `SERVER_ERROR`.

**Endpoint** (30 endpoint, versi lengkap dengan contoh JSON ada di API doc):

| Modul | Method & URL | Auth | Param utama | Nest | Kotlin |
|---|---|---|---|---|---|
| Auth | `POST /api/auth/signup` | – | nama, email, password, confirm_password | cek email, hash, buat token | RegisterActivity, simpan sesi |
| Auth | `POST /api/auth/signin` | – | email, password | cek password, buat token | LoginActivity, daftar token FCM |
| Auth | `POST /api/auth/refresh` | – | refresh_token | cabut token lama, buat pasangan baru | otomatis via OkHttp Authenticator saat 401 |
| Auth | `POST /api/auth/logout` | ✓ | refresh_token, fcm_token | cabut refresh token & token FCM | tombol di Profil, unsubscribe topic |
| Profil | `GET /api/me` | ✓ | – | profil + kota pantauan + total laporan | ProfileFragment |
| Profil | `PATCH /api/me` | ✓ | multipart: nama, foto? | simpan, kompres foto | EditProfileActivity |
| Profil | `PUT /api/me/wilayah-pantauan` | ✓ | `{ wilayah_ids: [3,5] }` (1–5) | simpan | PilihKotaActivity, subscribe topic |
| Profil | `GET /api/me/reports` | ✓ | page, limit | laporan milik user | daftar di ProfileFragment |
| Wilayah | `GET /api/wilayah` | – | – | 5 kota hasil seed | PilihKotaActivity, filter feed |
| Wilayah | `GET /api/wilayah/resolve` | ✓ | lat, lng | point-in-polygon (turf) | CreateReportActivity, tampilkan kota saat ini |
| Laporan | `GET /api/reports` | ✓ | wilayah_id, kategori, sort, page, limit | filter, paging, isi `my_vote` | FeedFragment + cache Room |
| Laporan | `GET /api/reports/:id` | ✓ | – | detail + foto + status kejadian | ReportDetailActivity |
| Laporan | `POST /api/reports` | ✓ | multipart: kategori, urgensi, deskripsi, alamat, lat, lng, accuracy_m, images (0–3) | cek GPS & kota, simpan foto, embedding, rate limit | CreateReportActivity, draft via WorkManager |
| Laporan | `PATCH /api/reports/:id` | ✓ | deskripsi, urgensi, alamat | cek pemilik, kunci kategori & lokasi | EditReportActivity |
| Laporan | `POST /api/reports/:id/media` | ✓ | images (maks total 3) | cek jumlah, WebP | EditReportActivity |
| Laporan | `DELETE /api/reports/:id/media/:media_id` | ✓ | – | hapus file + data | EditReportActivity |
| Laporan | `DELETE /api/reports/:id` | ✓ | – | soft delete, pemilik/admin | popup menu + dialog |
| Vote | `PUT /api/reports/:id/vote` | ✓ | value 1 / -1 / 0 | simpan, hitung ulang, set diragukan | tombol Benar / Tidak benar |
| Vote | `PUT /api/kejadian/:id/vote` | ✓ | value 1 / -1 / 0 | hitung 24 jam, cek selesai | tombol Masih terjadi / Sudah beres |
| Komentar | `GET /api/reports/:id/comments` | ✓ | sort, page, limit | list, balasan 1 tingkat | RecyclerView di detail |
| Komentar | `POST /api/reports/:id/comments` | ✓ | body, parent_id? | simpan, notif ke pelapor | kolom komentar |
| Komentar | `DELETE /api/comments/:id` | ✓ | – | soft delete, pemilik/admin | long-click + popup menu |
| Peta | `GET /api/map/kejadian` | ✓ | bbox (minLng,minLat,maxLng,maxLat), kategori | GeoJSON: aktif, atau selesai < 1 hari | MapFragment, MapLibre + cluster |
| Peta | `GET /api/kejadian/:id` | ✓ | – | detail, kronologi, vote 24 jam, daftar laporan | KejadianDetailActivity |
| Peta | `GET /api/reports/nearby` | ✓ | lat, lng, radius_m | urut jarak terdekat | "Di sekitarmu" di atas feed |
| AI | `GET /api/ai/summary` | ✓ | wilayah_id | baca hasil siklus terakhir | SummaryFragment |
| Notif | `PUT /api/devices/token` | ✓ | fcm_token, device_model | simpan token per HP | setelah login & `onNewToken` |
| Notif | `GET /api/notifications` | ✓ | page, limit | list + `unread_count` | NotificationActivity, badge lonceng |
| Notif | `PATCH /api/notifications/:id/read` | ✓ | – | set dibaca | saat notifikasi diklik |
| Notif | `PATCH /api/notifications/read-all` | ✓ | – | tandai semua | menu "Tandai semua dibaca" |

**Field response penting:**
- `my_vote` di laporan dan kejadian berisi 1, -1, atau 0.
- Laporan membawa `kejadian: { kejadian_id, status } | null`.
- Kejadian membawa `masih_terjadi_24j`, `sudah_beres_24j`, `pendukung_unik`, `berakhir_at`, `kronologi: [{ waktu, ringkasan, report_ids }]`.
- Ringkasan AI berisi `risk_level`, `kejadian[]`, `rekomendasi`.

---

## 10. Skema database (PostgreSQL)

Notasi: `PK` primary key, `FK` foreign key, `UK` unique, `?` boleh null.

```
users                  id PK uuid, nama varchar(100), email UK varchar(255), password_hash varchar(255),
                       foto_url text?, is_admin bool, created_at timestamptz
refresh_tokens         id PK uuid, user_id FK uuid, token_hash varchar(255), expires_at timestamptz, revoked_at timestamptz?
device_tokens          id PK uuid, user_id FK uuid, fcm_token UK text, device_model varchar(100)?, updated_at timestamptz
wilayah                id PK smallint (1–5, seed), nama varchar(50), boundary jsonb (GeoJSON), center_lat float8, center_lng float8
user_wilayah_pantauan  user_id PK,FK uuid, wilayah_id PK,FK smallint

reports                id PK uuid, user_id FK uuid, wilayah_id FK smallint, kejadian_id FK uuid?,
                       kategori enum, urgensi enum, deskripsi text, alamat varchar(255)?,
                       lat float8, lng float8, accuracy_m real,
                       benar_count int, tidak_benar_count int, comment_count int,
                       is_diragukan bool, is_relevan bool?, embedding float8[]?,
                       edited_at timestamptz?, deleted_at timestamptz?, created_at timestamptz
report_media           id PK uuid, report_id FK uuid, url text, thumb_url text?, size_kb int
report_votes           report_id PK,FK uuid, user_id PK,FK uuid, value smallint, updated_at timestamptz
comments               id PK uuid, report_id FK uuid, user_id FK uuid, parent_id FK uuid? (→ comments.id),
                       body text, deleted_at timestamptz?, created_at timestamptz

kejadian               id PK uuid, wilayah_id FK smallint, kategori enum, judul varchar(150)?, lat float8, lng float8,
                       status enum, urgensi_max enum, is_marker bool,
                       pendukung_unik int, penyangkal_unik int, jumlah_laporan int,
                       embedding float8[], kronologi jsonb?, berakhir_at timestamptz, selesai_at timestamptz?, updated_at timestamptz
kejadian_votes         kejadian_id PK,FK uuid, user_id PK,FK uuid, value smallint, updated_at timestamptz

ai_summaries           id PK uuid, wilayah_id FK smallint, siklus_at timestamptz, risk_level enum, content jsonb, ai_available bool
notifications          id PK uuid, user_id FK uuid, tipe enum, judul varchar(150),
                       report_id FK uuid?, kejadian_id FK uuid?, is_read bool, created_at timestamptz
```

**Relasi:**
- users 1 → 0..n: refresh_tokens, device_tokens, user_wilayah_pantauan, reports, report_votes, comments, kejadian_votes, notifications
- wilayah 1 → 0..n: user_wilayah_pantauan, reports, kejadian, ai_summaries
- kejadian 0..1 → 1..n reports (`kejadian_id` null sampai siklus AI)
- reports 1 → 0..n: report_media, report_votes, comments; notifications (opsional)
- kejadian 1 → 0..n: kejadian_votes; notifications (opsional)
- comments 0..1 → 0..n comments (balasan lewat `parent_id`)

**Enum:**
- `kejadian.status`: aktif | selesai | kedaluwarsa
- `notifications.tipe`: ringkasan_kota | komentar | jadi_marker | selesai | kedaluwarsa
- `kategori`, `urgensi`, `risk_level`: **belum final**. Yang sudah muncul di contoh API doc: kategori `bencana`, urgensi `darurat`, risk_level `sedang`.

**Index:**
- `reports(wilayah_id, created_at)` untuk feed
- `reports(kejadian_id)`
- `kejadian(wilayah_id, status)` untuk peta
- `kejadian_votes(kejadian_id, updated_at)` untuk hitungan 24 jam
- `notifications(user_id, is_read)`

**Catatan desain:**
- Kolom hitungan adalah cache dan diupdate dalam transaksi yang sama dengan vote/komentar: `benar_count`, `tidak_benar_count`, `comment_count`, `pendukung_unik`, `penyangkal_unik`, `jumlah_laporan`.
- `masih_terjadi_24j` dan `sudah_beres_24j` tidak disimpan, tapi dihitung saat query.
- Hapus = soft delete lewat `deleted_at`.
- Vote batal (value 0) = baris vote dihapus. PK gabungan memastikan 1 user cuma bisa 1 vote.
- Embedding pakai `float8[]` (Prisma `Float[]`), tanpa pgvector. Cosine dihitung di Nest untuk kandidat dalam radius 500 m.
- Batas kota disimpan sebagai GeoJSON di `jsonb` dan dicek pakai turf, tanpa PostGIS.
- `ai_summaries.content` (jsonb) berisi daftar kejadian, kronologi, dan rekomendasi.

---

## 11. Sengaja tidak dipakai di fase 1

| Item | Alasan |
|---|---|
| Kecamatan | Cakupan cukup 5 kota |
| Kepulauan Seribu | Fokus 5 kota daratan dulu |
| Sistem nama samaran / anonim | Laporan tampil dengan profil yang diisi user sendiri |
| Vote komentar | Ditunda. Validitas cukup dari vote laporan + jumlah pelapor unik |
| BMKG | Ditunda ke fase production |
| Google Maps SDK | Diganti MapLibre + OpenFreeMap |
| Compose, Hilt, Paging 3 | Di luar materi (T3) |
| Foreground service | Cukup push FCM per siklus AI |
| Gemini | Diganti Hugging Face router |
| PostGIS, pgvector | Cukup turf + `float8[]` untuk skala tugas |

---

## 12. Artefak yang sudah ada

- **API doc Fase 1** (versi terbaru, format tabel per modul + kolom "Dikoding di"): https://claude.ai/artifact/StewCWbZNSU8jCVKthnk9B
- **Review & Mapping Ulang API** (versi awal, **sebagian sudah usang**): https://claude.ai/artifact/BuXEnmVqM2idNSrofCkJV2
  - Masih menyebut Compose/Hilt/Paging/MapLibre Compose dan validitas lewat komentar.
  - Ada tab "Mapping fitur" yang masih kosong.
- **ERD draw.io**: `sigap-ri-erd.drawio` (13 tabel, 20 relasi). Lampirkan ulang file-nya kalau chat baru perlu.
- **Materi kuliah**: `MATERI_MTS.md` (aturan tier T1/T2/T3) dan slide `Week_13_Project_Presentation.pptx`.

---

## 13. Belum diputuskan / langkah berikutnya

1. **Tipe ID:** ERD pakai `uuid`, tapi contoh di API doc pakai angka (`user_id: 7`, `report_id: 101`). Pilih salah satu lalu samakan.
   - `int` autoincrement lebih gampang dibaca dan di-debug.
   - `uuid` gak bisa ditebak dari luar.
2. **Daftar nilai enum** `kategori`, `urgensi`, `risk_level`.
3. **Model LLM** di HF router (belum dipilih). Kalibrasi ambang cosine 0.90 pakai 30–50 pasangan contoh.
4. **Hosting:** penyedia PostgreSQL cloud, storage foto (Supabase Storage atau Cloudinary), dan tempat deploy Nest.
5. **Bikin `schema.prisma`** dari skema di bagian 10.
6. **Konfirmasi tim:** vote batal = baris dihapus.
7. **Rapikan review doc** (atau abaikan saja) supaya sesuai file ini.
8. **Siapkan justifikasi T3** untuk MapLibre dan Glide/Coil di presentasi.
