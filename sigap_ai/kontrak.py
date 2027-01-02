"""Kontrak JSON siklus AI: backend mengirim snapshot satu kota, layanan ini membalas keputusan.

Cermin persis dari `sigap-be/src/modules/ai/kontrak.ts`. Penjelasan field: docs/KONTRAK.md.
Ubah bentuk apa pun = naikkan VERSI_KONTRAK di kedua repo.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from sigap_ai.enums import Kategori, RiskLevel, Urgensi

VERSI_KONTRAK = "1"
DIMENSI_EMBEDDING = 384


def _wajib_utc(t: datetime) -> datetime:
    if t.tzinfo is None:
        raise ValueError("waktu wajib punya zona waktu (ISO 8601, contoh 2026-12-01T07:00:00Z)")
    return t


Waktu = Annotated[datetime, AfterValidator(_wajib_utc)]
_DIM = DIMENSI_EMBEDDING
Embedding = Annotated[list[float], Field(min_length=_DIM, max_length=_DIM)]
WilayahId = Annotated[int, Field(ge=1)]  # daftar wilayah milik backend
Lat = Annotated[float, Field(ge=-90, le=90)]
Lng = Annotated[float, Field(ge=-180, le=180)]


class _Model(BaseModel):
    # Request ditolak kalau ada field asing (salah ketik di backend ketahuan cepat).
    model_config = ConfigDict(extra="forbid")


class Kronologi(_Model):
    waktu: Waktu
    ringkasan: str
    report_ids: list[UUID]


class _Vote(_Model):
    vote_benar_user_ids: list[UUID] = []
    vote_tidak_benar_user_ids: list[UUID] = []


class LaporanBaru(_Vote):
    id: UUID
    user_id: UUID
    kategori: Kategori
    urgensi: Urgensi
    deskripsi: str
    lat: Lat
    lng: Lng
    created_at: Waktu
    embedding: Embedding | None = None


class LaporanAnggota(_Vote):
    id: UUID
    user_id: UUID
    urgensi: Urgensi
    deskripsi: str
    created_at: Waktu
    is_relevan: bool | None = None


class KejadianAktif(_Model):
    id: UUID
    kategori: Kategori
    lat: Lat
    lng: Lng
    embedding: Embedding
    jumlah_laporan: int = Field(ge=0)
    urgensi_max: Urgensi
    judul: str | None = None
    kronologi: list[Kronologi] = []
    is_marker: bool
    laporan: list[LaporanAnggota]


class SiklusRequest(_Model):
    versi_kontrak: Literal["1"]
    wilayah_id: WilayahId
    waktu_siklus: Waktu
    laporan_baru: list[LaporanBaru]
    kejadian_aktif: list[KejadianAktif]


class LaporanHasil(_Model):
    id: UUID
    kejadian_id: UUID | None
    embedding: Embedding | None
    is_relevan: bool | None


class KejadianHasil(_Model):
    id: UUID
    baru: bool
    kategori: Kategori
    lat: Lat
    lng: Lng
    embedding: Embedding
    jumlah_laporan: int = Field(ge=0)
    urgensi_max: Urgensi
    judul: str | None = Field(max_length=150)
    kronologi: list[Kronologi]
    pendukung_unik: int = Field(ge=0)
    penyangkal_unik: int = Field(ge=0)
    is_marker: bool
    jadi_marker: bool
    laporan_masuk: list[UUID]


class Ringkasan(_Model):
    risk_level: RiskLevel
    rekomendasi: str
    kejadian_ids: list[UUID]


class Gagal(_Model):
    report_id: UUID
    alasan: str


class SiklusResponse(_Model):
    versi_kontrak: Literal["1"] = VERSI_KONTRAK
    wilayah_id: WilayahId
    ai_available: bool
    laporan: list[LaporanHasil]
    kejadian: list[KejadianHasil]
    ringkasan: Ringkasan | None
    gagal: list[Gagal]
