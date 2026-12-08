import pytest

from sigap_ai.preprocess import bersihkan_teks, potong_teks


def test_rapikan_spasi_newline_dan_tab():
    assert bersihkan_teks("  banjir\n\ndi   Kemang\t Raya  ") == "banjir di Kemang Raya"


def test_normalisasi_nfkc_huruf_fullwidth():
    assert bersihkan_teks("ＢＡＮＪＩＲ ２ｍ") == "BANJIR 2m"


def test_buang_karakter_tak_terlihat():
    # zero-width space, zero-width joiner, soft hyphen, BOM
    teks = "ban​jir di­ Kemang﻿‍"
    assert bersihkan_teks(teks) == "banjir di Kemang"


def test_makna_tidak_diubah():
    teks = "Jalan TIDAK bisa dilewati, air 50 cm! Jl. Kemang 12."
    assert bersihkan_teks(teks) == teks


def test_emoji_dipertahankan():
    assert bersihkan_teks("banjir 🌊 parah") == "banjir 🌊 parah"


@pytest.mark.parametrize("kosong", [None, "", "   ", "\n\t", "​​"])
def test_teks_kosong_jadi_string_kosong(kosong):
    assert bersihkan_teks(kosong) == ""


def test_potong_di_batas_kata():
    teks = "kata " * 50  # 250 karakter
    hasil = bersihkan_teks(teks, max_chars=103)
    assert len(hasil) <= 103
    assert not hasil.endswith(" ")
    assert hasil.split(" ")[-1] == "kata"


def test_potong_paksa_kalau_tidak_ada_spasi_dekat_batas():
    teks = "a" * 300
    assert potong_teks(teks, 100) == "a" * 100


def test_teks_pendek_tidak_dipotong():
    assert potong_teks("banjir", 100) == "banjir"


def test_max_chars_tidak_valid():
    with pytest.raises(ValueError):
        bersihkan_teks("banjir", max_chars=0)
