import hashlib
import threading

import numpy as np
import pytest

from sigap_ai.config import Settings
from sigap_ai.embedding import DIMENSI, EmbeddingService, TeksKosongError


class EncoderPalsu:
    """Pengganti SentenceTransformer: vektor acak tapi tetap untuk teks yang sama."""

    def __init__(self, dimensi: int = DIMENSI):
        self.dimensi = dimensi
        self.panggilan: list[tuple[list[str], dict]] = []

    def encode(self, inputs, **kwargs):
        self.panggilan.append((list(inputs), kwargs))
        baris = []
        for teks in inputs:
            seed = int(hashlib.sha256(teks.encode()).hexdigest()[:8], 16)
            v = np.random.default_rng(seed).normal(size=self.dimensi)
            if kwargs.get("normalize_embeddings"):
                v = v / np.linalg.norm(v)
            baris.append(v)
        return np.asarray(baris, dtype=np.float32)


def buat_service(encoder=None, **kwargs):
    encoder = encoder or EncoderPalsu()
    jumlah_muat = []

    def pemuat(nama, device):
        jumlah_muat.append((nama, device))
        return encoder

    svc = EmbeddingService("model-palsu", pemuat=pemuat, **kwargs)
    return svc, encoder, jumlah_muat


def test_awalan_query_dan_teks_dibersihkan():
    svc, enc, _ = buat_service()
    svc.embed("  Banjir\n di Kemang  ")
    inputs, _ = enc.panggilan[0]
    assert inputs == ["query: Banjir di Kemang"]


def test_output_384_dimensi_dan_ternormalisasi():
    svc, enc, _ = buat_service()
    v = svc.embed("banjir")
    assert len(v) == DIMENSI
    assert all(isinstance(x, float) for x in v)
    assert np.linalg.norm(v) == pytest.approx(1.0, abs=1e-6)
    _, kwargs = enc.panggilan[0]
    assert kwargs["normalize_embeddings"] is True


def test_urutan_output_sama_dengan_input():
    svc, _, _ = buat_service()
    a, b = svc.embed_banyak(["banjir", "kebakaran"])
    assert a == svc.embed("banjir")
    assert b == svc.embed("kebakaran")


def test_model_dimuat_malas_dan_sekali_saja():
    svc, _, jumlah_muat = buat_service()
    assert not svc.sudah_dimuat
    assert jumlah_muat == []
    svc.embed("satu")
    svc.embed_banyak(["dua", "tiga"])
    assert jumlah_muat == [("model-palsu", "cpu")]


def test_model_dimuat_sekali_walau_dipanggil_banyak_thread():
    svc, _, jumlah_muat = buat_service()
    threads = [threading.Thread(target=svc.embed, args=(f"teks {i}",)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(jumlah_muat) == 1


def test_daftar_kosong_tidak_memuat_model():
    svc, _, jumlah_muat = buat_service()
    assert svc.embed_banyak([]) == []
    assert jumlah_muat == []


def test_teks_kosong_error_dengan_indeks():
    svc, enc, _ = buat_service()
    with pytest.raises(TeksKosongError) as info:
        svc.embed_banyak(["banjir", "   ", "macet"])
    assert info.value.indeks == 1
    assert enc.panggilan == []


def test_teks_panjang_dipotong_sebelum_masuk_model():
    svc, enc, _ = buat_service(max_chars=100)
    svc.embed("kata " * 100)
    inputs, _ = enc.panggilan[0]
    assert len(inputs[0]) <= len("query: ") + 100


def test_dimensi_model_salah_error():
    svc, _, _ = buat_service(encoder=EncoderPalsu(dimensi=768))
    with pytest.raises(RuntimeError, match="384"):
        svc.embed("banjir")


def test_dari_settings():
    settings = Settings(
        embed_model="intfloat/multilingual-e5-small",
        embed_device="cuda",
        embed_batch_size=8,
        embed_max_chars=500,
    )
    svc = EmbeddingService.dari_settings(settings)
    assert (svc.nama_model, svc.device, svc.batch_size, svc.max_chars) == (
        "intfloat/multilingual-e5-small",
        "cuda",
        8,
        500,
    )
    assert not svc.sudah_dimuat
