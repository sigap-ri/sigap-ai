"""Operasi vektor untuk embedding: cosine dan rata-rata (centroid) kejadian.

Embedding kejadian disimpan sebagai rata-rata mentah embedding anggotanya
(tidak dinormalisasi), supaya bisa diperbarui per laporan tanpa menghitung
ulang semua anggota. Karena panjang rata-rata itu kurang dari 1, perbandingan
WAJIB pakai cosine() yang membagi dengan panjang vektor, bukan dot product.
"""

from collections.abc import Sequence

import numpy as np

Vektor = Sequence[float]


def cosine(a: Vektor, b: Vektor) -> float:
    """Cosine similarity lengkap: dot(a, b) / (|a| * |b|)."""
    va = _ke_array(a)
    vb = _ke_array(b)
    if va.shape != vb.shape:
        raise ValueError(f"Dimensi beda: {va.shape[0]} vs {vb.shape[0]}")
    na = np.linalg.norm(va)
    nb = np.linalg.norm(vb)
    if na == 0 or nb == 0:
        raise ValueError("Vektor nol tidak punya arah, cosine tidak terdefinisi")
    return float(np.dot(va, vb) / (na * nb))


def normalisasi(v: Vektor) -> list[float]:
    """Skala vektor supaya panjangnya 1."""
    arr = _ke_array(v)
    n = np.linalg.norm(arr)
    if n == 0:
        raise ValueError("Vektor nol tidak bisa dinormalisasi")
    return (arr / n).tolist()


def rata_rata(vektor: Sequence[Vektor]) -> list[float]:
    """Rata-rata mentah beberapa vektor (centroid kejadian)."""
    if len(vektor) == 0:
        raise ValueError("Butuh minimal satu vektor")
    arr = np.asarray(vektor, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError("Semua vektor harus punya dimensi yang sama")
    return arr.mean(axis=0).tolist()


def tambah_ke_rata_rata(rata_lama: Vektor, jumlah_lama: int, baru: Vektor) -> list[float]:
    """Centroid baru setelah satu laporan masuk: (rata * n + baru) / (n + 1)."""
    if jumlah_lama < 0:
        raise ValueError("jumlah_lama tidak boleh negatif")
    lama = _ke_array(rata_lama)
    vb = _ke_array(baru)
    if lama.shape != vb.shape:
        raise ValueError(f"Dimensi beda: {lama.shape[0]} vs {vb.shape[0]}")
    return ((lama * jumlah_lama + vb) / (jumlah_lama + 1)).tolist()


def kurangi_dari_rata_rata(rata_lama: Vektor, jumlah_lama: int, keluar: Vektor) -> list[float]:
    """Centroid baru setelah satu laporan keluar (dihapus atau jadi diragukan)."""
    if jumlah_lama < 2:
        raise ValueError("Kejadian dengan kurang dari 2 laporan tidak bisa dikurangi")
    lama = _ke_array(rata_lama)
    vk = _ke_array(keluar)
    if lama.shape != vk.shape:
        raise ValueError(f"Dimensi beda: {lama.shape[0]} vs {vk.shape[0]}")
    return ((lama * jumlah_lama - vk) / (jumlah_lama - 1)).tolist()


def _ke_array(v: Vektor) -> np.ndarray:
    arr = np.asarray(v, dtype=np.float64)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError("Vektor harus 1 dimensi dan tidak kosong")
    return arr
