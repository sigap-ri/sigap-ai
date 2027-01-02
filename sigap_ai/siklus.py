"""Orkestrasi satu siklus kota: embed yang null, merge, LLM, marker, lalu susun response."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .config import Settings
from .kontrak import (
    KejadianHasil,
    Kronologi,
    LaporanHasil,
    Ringkasan,
    SiklusRequest,
    SiklusResponse,
)
from .llm.prompt import Permintaan, susun_permintaan
from .llm.skema import OutputLLM
from .marker import hitung_marker
from .merge import EmbedBanyak, HasilMerge, gabungkan


class KlienLLM(Protocol):
    def minta(self, p: Permintaan) -> OutputLLM | None: ...


def jalankan_siklus(
    req: SiklusRequest, embed_banyak: EmbedBanyak, klien_llm: KlienLLM | None, s: Settings
) -> SiklusResponse:
    h = gabungkan(
        req.laporan_baru,
        req.kejadian_aktif,
        embed_banyak,
        radius_m=s.ai_merge_radius_m,
        ambang=s.ai_merge_threshold,
    )
    p = susun_permintaan(h.kejadian, s.llm_max_laporan, s.llm_deskripsi_max_chars)
    out = klien_llm.minta(p) if p is not None and klien_llm is not None else None
    if p is None:
        ai_available = klien_llm is not None
    else:
        ai_available = out is not None

    ringkasan = None
    if out is not None:
        _terapkan(h, out)
        ringkasan = Ringkasan(
            risk_level=out.kota.risk_level,
            rekomendasi=out.kota.rekomendasi,
            kejadian_ids=list(dict.fromkeys(out.kota.kejadian_ids)),
        )

    kejadian = []
    for k in h.kejadian:
        m = hitung_marker(k.laporan, k.urgensi_max, k.is_marker_sebelumnya)
        kejadian.append(
            KejadianHasil(
                id=k.id,
                baru=k.baru,
                kategori=k.kategori,
                lat=k.lat,
                lng=k.lng,
                embedding=k.embedding,
                jumlah_laporan=k.jumlah_laporan,
                urgensi_max=k.urgensi_max,
                judul=k.judul,
                kronologi=k.kronologi,
                pendukung_unik=m.pendukung_unik,
                penyangkal_unik=m.penyangkal_unik,
                is_marker=m.is_marker,
                jadi_marker=m.jadi_marker,
                laporan_masuk=k.laporan_masuk,
            )
        )
    return SiklusResponse(
        wilayah_id=req.wilayah_id,
        ai_available=ai_available,
        laporan=h.laporan,
        kejadian=kejadian,
        ringkasan=ringkasan,
        gagal=h.gagal,
    )


def _terapkan(h: HasilMerge, out: OutputLLM) -> None:
    """Tulis is_relevan, judul, kronologi dari LLM ke hasil merge (in place)."""
    relevan: dict[UUID, bool] = {lap.id: lap.is_relevan for lap in out.laporan}
    hasil_per_id = {lh.id: lh for lh in h.laporan}
    teks = {k.id: k for k in out.kejadian}
    for k in h.kejadian:
        for i, lap in enumerate(k.laporan):
            if lap.is_relevan is not None or lap.id not in relevan:
                continue
            k.laporan[i] = lap.model_copy(update={"is_relevan": relevan[lap.id]})
            if lap.id in hasil_per_id:
                hasil_per_id[lap.id].is_relevan = relevan[lap.id]
            else:  # anggota lama yang baru berhasil dinilai
                h.laporan.append(
                    LaporanHasil(
                        id=lap.id, kejadian_id=k.id, embedding=None, is_relevan=relevan[lap.id]
                    )
                )
        if k.id in teks:
            k.judul = (teks[k.id].judul or "").strip() or k.judul
            k.kronologi = [Kronologi(**b.model_dump()) for b in teks[k.id].kronologi]
