"""Gabung laporan baru ke kejadian (fungsi murni; model embedding dioper sebagai fungsi).

Kandidat untuk satu laporan = kejadian dengan kategori sama, jarak <= radius dari lokasi kejadian,
dan cosine embedding >= ambang. Dipilih cosine tertinggi; tanpa kandidat dibuat kejadian baru.
Kejadian baru di siklus ini ikut jadi kandidat laporan berikutnya.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from .enums import Kategori, Urgensi, urgensi_max
from .geo import haversine_m
from .kontrak import Gagal, KejadianAktif, Kronologi, LaporanAnggota, LaporanBaru, LaporanHasil
from .preprocess import bersihkan_teks
from .vector import cosine, tambah_ke_rata_rata

EmbedBanyak = Callable[[list[str]], list[list[float]]]


@dataclass
class KejadianKerja:
    """Kejadian yang sedang diolah satu siklus. `laporan` = anggota lama + yang baru masuk."""

    id: UUID
    baru: bool
    kategori: Kategori
    lat: float
    lng: float
    embedding: list[float]
    jumlah_laporan: int
    urgensi_max: Urgensi
    judul: str | None
    kronologi: list[Kronologi]
    is_marker_sebelumnya: bool
    laporan: list[LaporanAnggota]
    laporan_masuk: list[UUID] = field(default_factory=list)

    @classmethod
    def dari_aktif(cls, k: KejadianAktif) -> KejadianKerja:
        return cls(
            id=k.id,
            baru=False,
            kategori=k.kategori,
            lat=k.lat,
            lng=k.lng,
            embedding=list(k.embedding),
            jumlah_laporan=k.jumlah_laporan,
            urgensi_max=k.urgensi_max,
            judul=k.judul,
            kronologi=list(k.kronologi),
            is_marker_sebelumnya=k.is_marker,
            laporan=list(k.laporan),
        )

    @classmethod
    def dari_laporan(cls, lap: LaporanBaru, embedding: list[float]) -> KejadianKerja:
        """Kejadian kosong di lokasi laporan; laporannya masuk lewat `terima`."""
        return cls(
            id=uuid4(),
            baru=True,
            kategori=lap.kategori,
            lat=lap.lat,
            lng=lap.lng,
            embedding=embedding,
            jumlah_laporan=0,
            urgensi_max=lap.urgensi,
            judul=None,
            kronologi=[],
            is_marker_sebelumnya=False,
            laporan=[],
        )

    def terima(self, lap: LaporanBaru, embedding: list[float]) -> None:
        """Centroid embedding dan lokasi = rata-rata anggota, diperbarui per laporan."""
        n = self.jumlah_laporan
        self.embedding = tambah_ke_rata_rata(self.embedding, n, embedding)
        self.lat = (self.lat * n + lap.lat) / (n + 1)
        self.lng = (self.lng * n + lap.lng) / (n + 1)
        self.jumlah_laporan = n + 1
        self.urgensi_max = urgensi_max([self.urgensi_max, lap.urgensi])
        self.laporan.append(
            LaporanAnggota(
                id=lap.id,
                user_id=lap.user_id,
                urgensi=lap.urgensi,
                deskripsi=lap.deskripsi,
                created_at=lap.created_at,
                is_relevan=None,
                vote_benar_user_ids=lap.vote_benar_user_ids,
                vote_tidak_benar_user_ids=lap.vote_tidak_benar_user_ids,
            )
        )
        self.laporan_masuk.append(lap.id)


@dataclass
class HasilMerge:
    kejadian: list[KejadianKerja]
    laporan: list[LaporanHasil]
    gagal: list[Gagal]


def gabungkan(
    laporan_baru: Sequence[LaporanBaru],
    kejadian_aktif: Sequence[KejadianAktif],
    embed_banyak: EmbedBanyak,
    radius_m: float,
    ambang: float,
) -> HasilMerge:
    """`embed_banyak` dipanggil sekali (satu batch) untuk laporan yang embedding-nya null."""
    kejadian = [KejadianKerja.dari_aktif(k) for k in kejadian_aktif]
    valid: list[LaporanBaru] = []
    gagal: list[Gagal] = []
    for lap in sorted(laporan_baru, key=lambda lap: lap.created_at):
        if bersihkan_teks(lap.deskripsi):
            valid.append(lap)
        else:
            gagal.append(Gagal(report_id=lap.id, alasan="deskripsi kosong setelah dibersihkan"))

    tanpa = [lap for lap in valid if lap.embedding is None]
    baru_dihitung = embed_banyak([lap.deskripsi for lap in tanpa]) if tanpa else []
    dihitung = dict(zip([lap.id for lap in tanpa], baru_dihitung, strict=True))

    hasil: list[LaporanHasil] = []
    for lap in valid:
        emb = dihitung.get(lap.id) or list(lap.embedding or [])
        tujuan = _kandidat_terbaik(lap, emb, kejadian, radius_m, ambang)
        if tujuan is None:
            tujuan = KejadianKerja.dari_laporan(lap, emb)
            kejadian.append(tujuan)
        tujuan.terima(lap, emb)
        # embedding null di respons = tidak berubah (sudah tersimpan di backend).
        hasil.append(
            LaporanHasil(
                id=lap.id, kejadian_id=tujuan.id, embedding=dihitung.get(lap.id), is_relevan=None
            )
        )
    return HasilMerge(kejadian=kejadian, laporan=hasil, gagal=gagal)


def _kandidat_terbaik(
    lap: LaporanBaru,
    emb: list[float],
    kejadian: Sequence[KejadianKerja],
    radius_m: float,
    ambang: float,
) -> KejadianKerja | None:
    terbaik: KejadianKerja | None = None
    skor_terbaik = -2.0
    for k in kejadian:
        if k.kategori != lap.kategori or haversine_m(lap.lat, lap.lng, k.lat, k.lng) > radius_m:
            continue
        skor = cosine(emb, k.embedding)
        if skor >= ambang and skor > skor_terbaik:
            terbaik, skor_terbaik = k, skor
    return terbaik
