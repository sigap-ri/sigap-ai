"""Enum domain, sama persis dengan enum PostgreSQL di repo backend (migrasi 0004, DATABASE.md).

SEMENTARA: nilai kategori, urgensi, dan risk_level belum disepakati final oleh tim. Kalau berubah,
ubah bersamaan di backend (migrasi baru + `src/modules/ai/kontrak.ts`) dan naikkan VERSI_KONTRAK.
"""

from enum import StrEnum


class Kategori(StrEnum):
    BENCANA = "bencana"
    KECELAKAAN = "kecelakaan"
    KRIMINALITAS = "kriminalitas"
    INFRASTRUKTUR = "infrastruktur"
    KESEHATAN = "kesehatan"
    LAINNYA = "lainnya"


class Urgensi(StrEnum):
    """Urutan deklarasi = ringan ke berat (dipakai untuk urgensi_max)."""

    RENDAH = "rendah"
    SEDANG = "sedang"
    TINGGI = "tinggi"
    DARURAT = "darurat"

    @property
    def tingkat(self) -> int:
        return list(Urgensi).index(self)


def urgensi_max(nilai: list[Urgensi]) -> Urgensi:
    """Urgensi paling berat dari daftar (minimal satu)."""
    if not nilai:
        raise ValueError("Butuh minimal satu urgensi")
    return max(nilai, key=lambda u: u.tingkat)


class RiskLevel(StrEnum):
    RENDAH = "rendah"
    SEDANG = "sedang"
    TINGGI = "tinggi"


class StatusKejadian(StrEnum):
    AKTIF = "aktif"
    SELESAI = "selesai"
    KEDALUWARSA = "kedaluwarsa"
