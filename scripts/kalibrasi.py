"""Kalibrasi ambang merge dari CSV pasangan laporan berlabel.

Pakai:
    python -m scripts.kalibrasi data/kalibrasi.csv
    python -m scripts.kalibrasi data/kalibrasi.csv --out hasil/skor.csv --presisi-min 0.95

Format CSV (UTF-8): teks_a,teks_b,label[,catatan]
label = sama | beda. Isi pasangan yang kategorinya sama dan lokasinya
berdekatan (<= 500 m), karena di kondisi itulah cosine yang menentukan.
"""

import argparse
import csv
import sys
from pathlib import Path

from sigap_ai.config import get_settings
from sigap_ai.embedding import EmbeddingService
from sigap_ai.kalibrasi import (
    baca_csv,
    evaluasi,
    histogram_teks,
    ringkas,
    sapu_ambang,
    sarankan_ambang,
)
from sigap_ai.vector import cosine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path, help="CSV pasangan berlabel")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("hasil/skor_kalibrasi.csv"),
        help="file CSV skor per pasangan (default: hasil/skor_kalibrasi.csv)",
    )
    parser.add_argument(
        "--presisi-min",
        type=float,
        default=1.0,
        help="presisi minimal untuk saran utama (default 1.0 = nol salah gabung)",
    )
    args = parser.parse_args(argv)

    try:
        pasangan = baca_csv(args.csv)
    except (OSError, ValueError) as e:
        print(f"Gagal baca CSV: {e}", file=sys.stderr)
        return 1

    settings = get_settings()
    svc = EmbeddingService.dari_settings(settings)
    print(f"Model: {svc.nama_model} ({svc.device}), {len(pasangan)} pasangan")

    # Embed tiap teks unik sekali saja
    teks_unik = sorted({p.teks_a for p in pasangan} | {p.teks_b for p in pasangan})
    vektor = dict(zip(teks_unik, svc.embed_banyak(teks_unik), strict=True))
    skor = [cosine(vektor[p.teks_a], vektor[p.teks_b]) for p in pasangan]

    skor_sama = [s for s, p in zip(skor, pasangan, strict=True) if p.sama]
    skor_beda = [s for s, p in zip(skor, pasangan, strict=True) if not p.sama]

    print("\n== Distribusi cosine ==")
    for nama, daftar in (("sama", skor_sama), ("beda", skor_beda)):
        r = ringkas(daftar)
        print(
            f"{nama:>5}: n={r['n']:<3} min={r['min']:.3f} median={r['median']:.3f} "
            f"rata={r['rata']:.3f} max={r['max']:.3f}"
        )
    print("\n# = sama, o = beda")
    print(histogram_teks(skor_sama, skor_beda))

    print("\n== Sapuan ambang (hanya baris yang hasilnya berubah) ==")
    print(f"{'ambang':>7} {'presisi':>8} {'recall':>7} {'f1':>6}  salah_gabung salah_pisah")
    sebelumnya = None
    for h in sapu_ambang(skor_sama, skor_beda):
        kunci = (h.tp, h.fp)
        if kunci != sebelumnya:
            print(
                f"{h.ambang:>7.3f} {h.presisi:>8.2f} {h.recall:>7.2f} {h.f1:>6.2f}  "
                f"{h.fp:>12} {h.fn:>11}"
            )
            sebelumnya = kunci

    saran = sarankan_ambang(skor_sama, skor_beda, presisi_min=args.presisi_min)
    sekarang = evaluasi(skor_sama, skor_beda, settings.ai_merge_threshold)
    print("\n== Saran ==")
    print(f"Ambang disarankan : {saran.ambang:.3f}")
    print(f"Alasan            : {saran.alasan}")
    print(
        f"F1 terbaik        : ambang {saran.terbaik_f1.ambang:.3f} "
        f"(presisi {saran.terbaik_f1.presisi:.2f}, recall {saran.terbaik_f1.recall:.2f})"
    )
    print(
        f"Ambang sekarang   : {settings.ai_merge_threshold:.3f} "
        f"(salah gabung {sekarang.fp}, salah pisah {sekarang.fn})"
    )
    if len(pasangan) < 30:
        print(
            f"\nPeringatan: baru {len(pasangan)} pasangan. "
            "Target 30-50 supaya saran bisa dipercaya."
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["baris", "label", "skor", "prediksi", "teks_a", "teks_b", "catatan"])
        urut = sorted(zip(skor, pasangan, strict=True), key=lambda x: x[0], reverse=True)
        for s, p in urut:
            prediksi = "sama" if s >= saran.ambang else "beda"
            label = "sama" if p.sama else "beda"
            w.writerow([p.baris, label, f"{s:.4f}", prediksi, p.teks_a, p.teks_b, p.catatan])
    print(f"\nSkor per pasangan disimpan di {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
