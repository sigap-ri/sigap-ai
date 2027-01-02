"""Bentuk output LLM: JSON schema strict untuk Groq + validasi isi terhadap input.

Schema strict Groq: semua field `required`, setiap object `additionalProperties: false`.
Batas yang tidak dijamin schema (panjang judul, id yang dikenal, urutan waktu) dicek di `validasi`.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from ..enums import RiskLevel

MAKS_JUDUL = 150


def _objek(properti: dict) -> dict:
    return {
        "type": "object",
        "properties": properti,
        "required": list(properti),
        "additionalProperties": False,
    }


_TEKS = {"type": "string"}
_IDS = {"type": "array", "items": _TEKS}

JSON_SCHEMA = _objek(
    {
        "laporan": {
            "type": "array",
            "items": _objek({"id": _TEKS, "is_relevan": {"type": "boolean"}}),
        },
        "kejadian": {
            "type": "array",
            "items": _objek(
                {
                    "id": _TEKS,
                    "judul": {"type": ["string", "null"]},
                    "kronologi": {
                        "type": "array",
                        "items": _objek({"waktu": _TEKS, "ringkasan": _TEKS, "report_ids": _IDS}),
                    },
                }
            ),
        },
        "kota": _objek(
            {
                "risk_level": {"type": "string", "enum": [r.value for r in RiskLevel]},
                "rekomendasi": _TEKS,
                "kejadian_ids": _IDS,
            }
        ),
    }
)


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LaporanLLM(_M):
    id: UUID
    is_relevan: bool


class KronologiLLM(_M):
    waktu: datetime
    ringkasan: str
    report_ids: list[UUID]


class KejadianLLM(_M):
    id: UUID
    judul: str | None
    kronologi: list[KronologiLLM]


class KotaLLM(_M):
    risk_level: RiskLevel
    rekomendasi: str
    kejadian_ids: list[UUID]


class OutputLLM(_M):
    laporan: list[LaporanLLM]
    kejadian: list[KejadianLLM]
    kota: KotaLLM


class OutputTidakValid(ValueError):
    """Output LLM bisa di-parse tapi isinya tidak cocok dengan input (dianggap gagal)."""


def validasi(
    teks: str,
    laporan_dinilai: set[UUID],
    anggota_per_kejadian: dict[UUID, set[UUID]],
    semua_kejadian: set[UUID],
) -> OutputLLM:
    """Parse JSON lalu cek semua id dikenal. Lempar ValueError kalau tidak valid."""
    out = OutputLLM.model_validate_json(teks)
    for lap in out.laporan:
        if lap.id not in laporan_dinilai:
            raise OutputTidakValid(f"laporan {lap.id} tidak diminta dinilai")
    relevan = {lap.id for lap in out.laporan if lap.is_relevan}
    for k in out.kejadian:
        anggota = anggota_per_kejadian.get(k.id)
        if anggota is None:
            raise OutputTidakValid(f"kejadian {k.id} tidak dikirim")
        judul = (k.judul or "").strip()
        # Tanpa laporan relevan (iklan, curhat) memang tidak ada yang bisa dijuduli.
        if (not judul and anggota & relevan) or len(judul) > MAKS_JUDUL:
            raise OutputTidakValid(f"judul kejadian {k.id} kosong atau > {MAKS_JUDUL} karakter")
        waktu = [b.waktu for b in k.kronologi]
        if any(t.tzinfo is None for t in waktu):
            raise OutputTidakValid(f"waktu kronologi {k.id} tanpa zona waktu")
        if waktu != sorted(waktu):
            raise OutputTidakValid(f"kronologi {k.id} tidak urut waktu")
        for b in k.kronologi:
            if not set(b.report_ids) <= anggota:
                raise OutputTidakValid(f"report_ids kronologi {k.id} bukan anggota kejadian itu")
    if not set(out.kota.kejadian_ids) <= semua_kejadian:
        raise OutputTidakValid("kota.kejadian_ids berisi kejadian yang tidak dikenal")
    return out
