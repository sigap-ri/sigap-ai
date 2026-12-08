"""Tahap 2: geo, marker, merge. Embedding sintetis supaya cosine bisa diatur persis."""

import math
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from sigap_ai.enums import Kategori, Urgensi
from sigap_ai.geo import haversine_m
from sigap_ai.kontrak import KejadianAktif, LaporanAnggota, LaporanBaru
from sigap_ai.marker import hitung_dukungan, hitung_marker
from sigap_ai.merge import gabungkan
from sigap_ai.vector import rata_rata

DIM = 384
T0 = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
LAT, LNG = -6.2615, 106.8106


def vek(cos_ke_e0: float, sumbu: int = 1) -> list[float]:
    """Vektor satuan dengan cosine ke e0 tepat `cos_ke_e0`."""
    v = [0.0] * DIM
    v[0] = cos_ke_e0
    v[sumbu] = math.sqrt(1 - cos_ke_e0**2)
    return v


E0 = vek(1.0)


def anggota(user=None, benar=(), tidak=(), relevan=True):
    return LaporanAnggota(
        id=uuid4(),
        user_id=user or uuid4(),
        urgensi=Urgensi.TINGGI,
        deskripsi="Banjir di Kemang",
        created_at=T0,
        is_relevan=relevan,
        vote_benar_user_ids=list(benar),
        vote_tidak_benar_user_ids=list(tidak),
    )


def baru(emb=None, menit=0, kategori=Kategori.BENCANA, lat=LAT, lng=LNG, **kw):
    return LaporanBaru(
        id=uuid4(),
        user_id=kw.get("user_id", uuid4()),
        kategori=kategori,
        urgensi=kw.get("urgensi", Urgensi.SEDANG),
        deskripsi=kw.get("deskripsi", "Banjir sepinggang di Jl. Kemang Raya"),
        lat=lat,
        lng=lng,
        created_at=T0 + timedelta(minutes=menit),
        embedding=emb,
    )


def aktif(emb=E0, kategori=Kategori.BENCANA, lat=LAT, lng=LNG):
    return KejadianAktif(
        id=uuid4(),
        kategori=kategori,
        lat=lat,
        lng=lng,
        embedding=emb,
        jumlah_laporan=1,
        urgensi_max=Urgensi.SEDANG,
        is_marker=False,
        laporan=[anggota()],
    )


def tanpa_embed(_teks):
    raise AssertionError("embed tidak boleh dipanggil")


def gabung(laporan, kejadian=(), embed=tanpa_embed):
    return gabungkan(laporan, list(kejadian), embed, radius_m=500, ambang=0.9)


# geo


def test_haversine_satu_derajat_lintang():
    assert haversine_m(0, 0, 1, 0) == pytest.approx(111_195, rel=1e-3)
    assert haversine_m(LAT, LNG, LAT, LNG) == 0


# marker


def test_ambang_tiga_biasa_dua_darurat():
    dua = [anggota(), anggota()]
    assert not hitung_marker(dua, Urgensi.TINGGI, False).is_marker
    assert hitung_marker(dua, Urgensi.DARURAT, False).is_marker
    assert hitung_marker([*dua, anggota()], Urgensi.TINGGI, False).is_marker


def test_pendukung_sama_dengan_penyangkal_bukan_marker():
    laporan = [anggota(tidak=[uuid4(), uuid4()]), anggota()]
    assert hitung_dukungan(laporan) == (2, 2)
    assert not hitung_marker(laporan, Urgensi.DARURAT, False).is_marker
    laporan.append(anggota(benar=[uuid4()]))
    assert hitung_marker(laporan, Urgensi.DARURAT, False).is_marker


def test_tanpa_laporan_relevan_bukan_marker():
    laporan = [anggota(relevan=None), anggota(relevan=False), anggota(relevan=None)]
    assert not hitung_marker(laporan, Urgensi.DARURAT, False).is_marker


def test_pelapor_yang_juga_vote_dihitung_sekali():
    u = uuid4()
    assert hitung_dukungan([anggota(user=u), anggota(benar=[u])]) == (2, 0)


def test_pelapor_tetap_pendukung_walau_vote_tidak_benar():
    u = uuid4()
    assert hitung_dukungan([anggota(user=u), anggota(tidak=[u])]) == (2, 0)


def test_bukan_pelapor_dua_sisi_pakai_saldo():
    plus, minus, nol = uuid4(), uuid4(), uuid4()
    laporan = [
        anggota(benar=[plus, minus, nol]),
        anggota(benar=[plus], tidak=[minus, nol]),
        anggota(tidak=[minus]),
    ]
    # 3 pelapor + plus = 4 pendukung; minus penyangkal; nol tidak dihitung
    assert hitung_dukungan(laporan) == (4, 1)


def test_jadi_marker_hanya_saat_berubah():
    laporan = [anggota(), anggota(), anggota()]
    assert hitung_marker(laporan, Urgensi.SEDANG, False).jadi_marker
    hasil = hitung_marker(laporan, Urgensi.SEDANG, True)
    assert hasil.is_marker and not hasil.jadi_marker


# merge


def test_masuk_kejadian_yang_cocok():
    k = aktif()
    lap = baru(emb=vek(0.95), urgensi=Urgensi.DARURAT)
    h = gabung([lap], [k])
    assert len(h.kejadian) == 1
    hk = h.kejadian[0]
    assert hk.id == k.id and not hk.baru
    assert hk.jumlah_laporan == 2 and hk.laporan_masuk == [lap.id]
    assert hk.urgensi_max == Urgensi.DARURAT
    assert h.laporan[0].kejadian_id == k.id
    assert h.laporan[0].embedding is None  # embedding dari backend tidak dikirim balik


@pytest.mark.parametrize(
    "lap",
    [
        baru(emb=vek(0.95), kategori=Kategori.KECELAKAAN),
        baru(emb=vek(0.95), lat=LAT + 0.005),  # ~556 m ke utara
        baru(emb=vek(0.85)),
    ],
    ids=["kategori-beda", "jarak-lebih-500m", "cosine-di-bawah-ambang"],
)
def test_tidak_digabung_jadi_kejadian_baru(lap):
    h = gabung([lap], [aktif()])
    assert len(h.kejadian) == 2
    lama, kb = h.kejadian
    assert lama.laporan_masuk == [] and lama.jumlah_laporan == 1
    assert kb.baru and kb.jumlah_laporan == 1 and kb.laporan_masuk == [lap.id]
    assert (kb.lat, kb.lng, kb.kategori) == (lap.lat, lap.lng, lap.kategori)


def test_pilih_cosine_tertinggi():
    jauh = aktif(emb=vek(0.92, sumbu=2))
    dekat = aktif(emb=vek(0.99, sumbu=2))
    h = gabung([baru(emb=E0)], [jauh, dekat])
    assert h.laporan[0].kejadian_id == dekat.id


def test_dua_laporan_baru_satu_kejadian_dalam_satu_siklus():
    a, b = baru(emb=E0, menit=1), baru(emb=vek(0.95), menit=0)
    h = gabung([a, b])
    assert len(h.kejadian) == 1
    assert h.kejadian[0].jumlah_laporan == 2
    assert h.kejadian[0].laporan_masuk == [b.id, a.id]  # urut created_at


def test_centroid_dan_lokasi_rata_rata_ulang():
    k = aktif()
    l1 = baru(emb=vek(0.96), menit=0, lat=LAT + 0.001)
    l2 = baru(emb=vek(0.94, sumbu=2), menit=1, lng=LNG + 0.001)
    hk = gabung([l1, l2], [k]).kejadian[0]
    assert hk.embedding == pytest.approx(rata_rata([E0, l1.embedding, l2.embedding]))
    assert hk.lat == pytest.approx((LAT * 2 + LAT + 0.001) / 3)
    assert hk.lng == pytest.approx((LNG * 2 + LNG + 0.001) / 3)


def test_deskripsi_kosong_masuk_gagal():
    lap = baru(emb=E0, deskripsi=" ​\n ")
    h = gabung([lap])
    assert h.kejadian == [] and h.laporan == []
    assert [g.report_id for g in h.gagal] == [lap.id]


def test_embedding_null_dihitung_satu_batch():
    panggilan: list[list[str]] = []

    def embed(teks):
        panggilan.append(teks)
        return [E0 for _ in teks]

    ada = baru(emb=vek(0.95), menit=0)
    n1, n2 = baru(menit=1, deskripsi="satu"), baru(menit=2, deskripsi="dua")
    h = gabung([n2, ada, n1], embed=embed)
    assert panggilan == [["satu", "dua"]]
    emb = {lh.id: lh.embedding for lh in h.laporan}
    assert emb[n1.id] == E0 and emb[n2.id] == E0 and emb[ada.id] is None
    assert len(h.kejadian) == 1


def test_laporan_baru_jadi_anggota_untuk_marker():
    u1, u2 = uuid4(), uuid4()
    h = gabung([baru(emb=E0, user_id=u1), baru(emb=E0, menit=1, user_id=u2)])
    anggota_baru = h.kejadian[0].laporan
    assert {a.user_id for a in anggota_baru} == {u1, u2}
    assert all(a.is_relevan is None for a in anggota_baru)
    assert hitung_dukungan(anggota_baru) == (2, 0)
