"""Aturan marker: kejadian tampil di peta kalau cukup didukung warga.

Pendukung = pelapor di kejadian itu, ditambah user lain yang saldo vote-nya positif.
Penyangkal = user bukan pelapor yang saldo vote-nya negatif. Saldo = jumlah vote Benar dikurangi
jumlah vote Tidak benar di semua laporan kejadian itu. Satu user dihitung sekali.
Pelapor selalu pendukung: dia saksi langsung, vote Tidak benar-nya biasanya soal detail laporan
lain, bukan menyangkal kejadiannya (keputusan terbuka #2, disetujui).
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from .enums import Urgensi
from .kontrak import LaporanAnggota


@dataclass(frozen=True)
class HasilMarker:
    pendukung_unik: int
    penyangkal_unik: int
    is_marker: bool
    jadi_marker: bool


def hitung_dukungan(laporan: Sequence[LaporanAnggota]) -> tuple[int, int]:
    """(pendukung_unik, penyangkal_unik) dari anggota sebuah kejadian."""
    pelapor: set[UUID] = {lap.user_id for lap in laporan}
    saldo: Counter[UUID] = Counter()
    for lap in laporan:
        saldo.update(lap.vote_benar_user_ids)
        saldo.subtract(lap.vote_tidak_benar_user_ids)
    lain = {u: s for u, s in saldo.items() if u not in pelapor}
    pendukung = len(pelapor) + sum(1 for s in lain.values() if s > 0)
    penyangkal = sum(1 for s in lain.values() if s < 0)
    return pendukung, penyangkal


def ambang_pendukung(urgensi_max: Urgensi) -> int:
    return 2 if urgensi_max == Urgensi.DARURAT else 3


def hitung_marker(
    laporan: Sequence[LaporanAnggota], urgensi_max: Urgensi, is_marker_sebelumnya: bool
) -> HasilMarker:
    pendukung, penyangkal = hitung_dukungan(laporan)
    is_marker = (
        any(lap.is_relevan is True for lap in laporan)
        and pendukung >= ambang_pendukung(urgensi_max)
        and pendukung > penyangkal
    )
    return HasilMarker(
        pendukung_unik=pendukung,
        penyangkal_unik=penyangkal,
        is_marker=is_marker,
        jadi_marker=is_marker and not is_marker_sebelumnya,
    )
