import pytest

from sigap_ai.kalibrasi import (
    baca_csv,
    evaluasi,
    histogram_teks,
    ringkas,
    sapu_ambang,
    sarankan_ambang,
)


def tulis_csv(tmp_path, isi: str):
    path = tmp_path / "pasangan.csv"
    path.write_text(isi, encoding="utf-8")
    return path


def test_baca_csv_valid(tmp_path):
    path = tulis_csv(
        tmp_path,
        "teks_a,teks_b,label,catatan\n"
        "banjir kemang,air tinggi di kemang,sama,\n"
        'banjir kemang,"pipa bocor, kemang",BEDA,huruf besar boleh\n',
    )
    pasangan = baca_csv(path)
    assert [p.sama for p in pasangan] == [True, False]
    assert pasangan[1].teks_b == "pipa bocor, kemang"
    assert pasangan[1].baris == 3


def test_baca_csv_kolom_kurang(tmp_path):
    path = tulis_csv(tmp_path, "teks_a,teks_b\na,b\n")
    with pytest.raises(ValueError, match="label"):
        baca_csv(path)


def test_baca_csv_semua_kesalahan_dilaporkan(tmp_path):
    path = tulis_csv(
        tmp_path,
        "teks_a,teks_b,label\na,b,mirip\n,b,sama\na,b,sama\nc,d,beda\n",
    )
    with pytest.raises(ValueError) as info:
        baca_csv(path)
    pesan = str(info.value)
    assert "baris 2" in pesan and "mirip" in pesan
    assert "baris 3" in pesan


def test_baca_csv_butuh_dua_label(tmp_path):
    path = tulis_csv(tmp_path, "teks_a,teks_b,label\na,b,sama\nc,d,sama\n")
    with pytest.raises(ValueError, match="minimal satu"):
        baca_csv(path)


def test_evaluasi_hitung_confusion():
    h = evaluasi([0.95, 0.91, 0.85], [0.92, 0.80], ambang=0.90)
    assert (h.tp, h.fp, h.fn, h.tn) == (2, 1, 1, 1)
    assert h.presisi == pytest.approx(2 / 3)
    assert h.recall == pytest.approx(2 / 3)


def test_evaluasi_tanpa_prediksi_sama():
    h = evaluasi([0.8], [0.7], ambang=0.99)
    assert h.presisi == 1.0
    assert h.recall == 0.0
    assert h.f1 == 0.0


def test_sapu_ambang_rentang_dan_langkah():
    hasil = sapu_ambang([0.9], [0.8], dari=0.80, sampai=0.90, langkah=0.05)
    assert [h.ambang for h in hasil] == [0.80, 0.85, 0.90]


def test_saran_terpisah_sempurna_ambil_titik_tengah():
    saran = sarankan_ambang([0.93, 0.95, 0.97], [0.82, 0.86, 0.89])
    assert saran.terpisah_sempurna
    assert saran.ambang == pytest.approx(0.91)
    assert (saran.utama.fp, saran.utama.fn) == (0, 0)


def test_saran_tumpang_tindih_utamakan_presisi():
    sama = [0.86, 0.90, 0.93, 0.96]
    beda = [0.80, 0.88, 0.91]
    saran = sarankan_ambang(sama, beda, presisi_min=1.0)
    assert not saran.terpisah_sempurna
    # Ambang terendah tanpa salah gabung ada tepat di atas 0.91
    assert saran.utama.fp == 0
    assert 0.91 < saran.ambang <= 0.93
    assert saran.utama.tp == 2


def test_ringkas():
    r = ringkas([0.8, 0.9, 1.0])
    assert r["n"] == 3
    assert r["median"] == pytest.approx(0.9)
    assert r["min"] == 0.8 and r["max"] == 1.0


def test_histogram_pakai_dua_simbol():
    teks = histogram_teks([0.95, 0.951], [0.85])
    assert "##" in teks
    assert "o" in teks
