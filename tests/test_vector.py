import math

import numpy as np
import pytest

from sigap_ai.vector import (
    cosine,
    kurangi_dari_rata_rata,
    normalisasi,
    rata_rata,
    tambah_ke_rata_rata,
)


def test_cosine_kasus_dasar():
    assert cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 1]) == pytest.approx(0.0)
    assert cosine([1, 0], [-1, 0]) == pytest.approx(-1.0)


def test_cosine_tidak_terpengaruh_panjang_vektor():
    assert cosine([1, 2, 3], [2, 4, 6]) == pytest.approx(1.0)


def test_cosine_dimensi_beda_error():
    with pytest.raises(ValueError, match="Dimensi beda"):
        cosine([1, 0], [1, 0, 0])


def test_cosine_vektor_nol_error():
    with pytest.raises(ValueError):
        cosine([0, 0], [1, 0])


def test_normalisasi_panjang_jadi_satu():
    v = normalisasi([3, 4])
    assert v == pytest.approx([0.6, 0.8])
    assert math.hypot(*v) == pytest.approx(1.0)


def test_rata_rata_vektor_ternormalisasi_lebih_pendek_dari_satu():
    a = normalisasi([1, 0])
    b = normalisasi([0, 1])
    c = rata_rata([a, b])
    assert np.linalg.norm(c) < 1
    # Ini alasan cosine() wajib dipakai: dot product saja memberi skor lebih rendah
    assert float(np.dot(c, a)) < cosine(c, a)


def test_tambah_ke_rata_rata_sama_dengan_hitung_ulang():
    rng = np.random.default_rng(0)
    vektor = [normalisasi(rng.normal(size=8)) for _ in range(5)]
    centroid = vektor[0]
    for i, v in enumerate(vektor[1:], start=1):
        centroid = tambah_ke_rata_rata(centroid, i, v)
    assert centroid == pytest.approx(rata_rata(vektor))


def test_kurangi_dari_rata_rata_sama_dengan_hitung_ulang():
    rng = np.random.default_rng(1)
    vektor = [normalisasi(rng.normal(size=8)) for _ in range(4)]
    hasil = kurangi_dari_rata_rata(rata_rata(vektor), 4, vektor[2])
    assert hasil == pytest.approx(rata_rata([vektor[0], vektor[1], vektor[3]]))


def test_kurangi_dari_kejadian_satu_laporan_error():
    with pytest.raises(ValueError):
        kurangi_dari_rata_rata([1.0, 0.0], 1, [1.0, 0.0])


def test_rata_rata_kosong_error():
    with pytest.raises(ValueError):
        rata_rata([])
