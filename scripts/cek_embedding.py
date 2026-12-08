"""Cek cepat model embedding asli: download, waktu load, dimensi, dan skor contoh.

Pakai:
    python -m scripts.cek_embedding
"""

import time

from sigap_ai.config import get_settings
from sigap_ai.embedding import EmbeddingService
from sigap_ai.vector import cosine

CONTOH = [
    "Banjir sepinggang di Jl. Kemang Raya, motor pada mogok",
    "air udah tinggi bgt di kemang raya, mobil kecil ga bisa lewat",
    "Pohon tumbang nutup jalan di Gatot Subroto arah Slipi",
    "Jalan berlubang besar di Jl. Ampera depan sekolah",
]


def main() -> None:
    svc = EmbeddingService.dari_settings(get_settings())
    print(f"Model: {svc.nama_model} ({svc.device})")

    t0 = time.perf_counter()
    svc.muat()
    print(f"Load model: {time.perf_counter() - t0:.1f} s")

    t0 = time.perf_counter()
    vektor = svc.embed_banyak(CONTOH)
    durasi = time.perf_counter() - t0
    print(f"Embed {len(CONTOH)} teks: {durasi * 1000:.0f} ms, dimensi {len(vektor[0])}")

    print("\nCosine antar contoh:")
    for i in range(len(CONTOH)):
        for j in range(i + 1, len(CONTOH)):
            print(f"  [{i}] vs [{j}]: {cosine(vektor[i], vektor[j]):.3f}")
    print("\nHarapan: [0] vs [1] (kejadian sama) paling tinggi.")
    for i, teks in enumerate(CONTOH):
        print(f"  [{i}] {teks}")


if __name__ == "__main__":
    main()
