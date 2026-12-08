"""Logika kalibrasi ambang merge (tanpa I/O model, supaya bisa dites).

Prediksi "sama" kalau cosine >= ambang, sama seperti aturan merge.
Salah gabung (dua kejadian beda jadi satu marker) lebih berbahaya daripada
salah pisah (satu kejadian muncul dua marker), jadi saran utama memprioritaskan
presisi.
"""

from __future__ import annotations

import csv
import statistics
from dataclasses import dataclass
from pathlib import Path

KOLOM_WAJIB = ("teks_a", "teks_b", "label")
LABEL_VALID = {"sama": True, "beda": False}


@dataclass(frozen=True)
class Pasangan:
    baris: int
    teks_a: str
    teks_b: str
    sama: bool
    catatan: str = ""


@dataclass(frozen=True)
class HasilAmbang:
    ambang: float
    tp: int  # sama, diprediksi sama (benar digabung)
    fp: int  # beda, diprediksi sama (salah gabung)
    fn: int  # sama, diprediksi beda (salah pisah)
    tn: int  # beda, diprediksi beda

    @property
    def presisi(self) -> float:
        # Tanpa prediksi "sama" berarti tidak ada salah gabung.
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) else 1.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) else 0.0

    @property
    def f1(self) -> float:
        p, r = self.presisi, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0


@dataclass(frozen=True)
class Saran:
    ambang: float
    alasan: str
    terpisah_sempurna: bool
    terbaik_f1: HasilAmbang
    utama: HasilAmbang


def baca_csv(path: str | Path) -> list[Pasangan]:
    """Baca CSV pasangan berlabel. Semua kesalahan dilaporkan sekaligus."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        kurang = [k for k in KOLOM_WAJIB if k not in header]
        if kurang:
            raise ValueError(f"Kolom wajib tidak ada: {', '.join(kurang)}")

        pasangan: list[Pasangan] = []
        kesalahan: list[str] = []
        for nomor, row in enumerate(reader, start=2):  # baris 1 = header
            row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            label = row.get("label", "").lower()
            if label not in LABEL_VALID:
                kesalahan.append(f"baris {nomor}: label '{label}' harus 'sama' atau 'beda'")
                continue
            if not row.get("teks_a") or not row.get("teks_b"):
                kesalahan.append(f"baris {nomor}: teks_a dan teks_b wajib diisi")
                continue
            pasangan.append(
                Pasangan(
                    baris=nomor,
                    teks_a=row["teks_a"],
                    teks_b=row["teks_b"],
                    sama=LABEL_VALID[label],
                    catatan=row.get("catatan", ""),
                )
            )

    if kesalahan:
        raise ValueError("CSV tidak valid:\n" + "\n".join(kesalahan))
    if not any(p.sama for p in pasangan) or all(p.sama for p in pasangan):
        raise ValueError("CSV harus punya minimal satu pasangan 'sama' dan satu 'beda'")
    return pasangan


def evaluasi(skor_sama: list[float], skor_beda: list[float], ambang: float) -> HasilAmbang:
    tp = sum(s >= ambang for s in skor_sama)
    fp = sum(s >= ambang for s in skor_beda)
    return HasilAmbang(
        ambang=round(ambang, 4),
        tp=tp,
        fp=fp,
        fn=len(skor_sama) - tp,
        tn=len(skor_beda) - fp,
    )


def sapu_ambang(
    skor_sama: list[float],
    skor_beda: list[float],
    dari: float = 0.50,
    sampai: float = 0.995,
    langkah: float = 0.005,
) -> list[HasilAmbang]:
    jumlah = int(round((sampai - dari) / langkah)) + 1
    return [evaluasi(skor_sama, skor_beda, dari + i * langkah) for i in range(jumlah)]


def ringkas(skor: list[float]) -> dict[str, float]:
    if not skor:
        raise ValueError("Daftar skor kosong")
    return {
        "n": len(skor),
        "min": min(skor),
        "median": statistics.median(skor),
        "rata": statistics.fmean(skor),
        "max": max(skor),
    }


def sarankan_ambang(
    skor_sama: list[float],
    skor_beda: list[float],
    presisi_min: float = 1.0,
) -> Saran:
    """Pilih ambang.

    1. Kalau semua skor "sama" di atas semua skor "beda", ambil titik tengah celahnya.
    2. Kalau tumpang tindih, ambil ambang terendah yang presisinya >= presisi_min
       (recall paling tinggi tanpa terlalu banyak salah gabung).
    """
    hasil = sapu_ambang(skor_sama, skor_beda)
    # Seri F1 dipecah ke ambang yang lebih tinggi (lebih aman).
    terbaik_f1 = max(hasil, key=lambda h: (h.f1, h.ambang))

    min_sama, max_beda = min(skor_sama), max(skor_beda)
    if min_sama > max_beda:
        ambang = round((min_sama + max_beda) / 2, 3)
        return Saran(
            ambang=ambang,
            alasan=(
                f"Terpisah sempurna: skor 'sama' terendah {min_sama:.3f} > "
                f"skor 'beda' tertinggi {max_beda:.3f}. Ambil titik tengah celah."
            ),
            terpisah_sempurna=True,
            terbaik_f1=terbaik_f1,
            utama=evaluasi(skor_sama, skor_beda, ambang),
        )

    kandidat = [h for h in hasil if h.presisi >= presisi_min and h.tp > 0]
    if kandidat:
        utama = min(kandidat, key=lambda h: h.ambang)
        alasan = (
            f"Tumpang tindih. Ambang terendah dengan presisi >= {presisi_min:.2f}: "
            f"{utama.tp}/{utama.tp + utama.fn} pasangan 'sama' tergabung, "
            f"{utama.fp} salah gabung."
        )
    else:
        utama = terbaik_f1
        alasan = (
            f"Tidak ada ambang dengan presisi >= {presisi_min:.2f}. "
            "Pakai F1 terbaik, dan cek ulang pasangan yang skornya tumpang tindih."
        )
    return Saran(
        ambang=utama.ambang,
        alasan=alasan,
        terpisah_sempurna=False,
        terbaik_f1=terbaik_f1,
        utama=utama,
    )


def histogram_teks(
    skor_sama: list[float],
    skor_beda: list[float],
    dari: float = 0.60,
    lebar: float = 0.02,
) -> str:
    """Histogram sederhana di terminal. '#' = sama, 'o' = beda."""
    semua = skor_sama + skor_beda
    bawah = min(dari, min(semua))
    jumlah_bin = int((1.0 - bawah) / lebar) + 1
    baris = []
    for i in range(jumlah_bin):
        lo = bawah + i * lebar
        hi = lo + lebar
        n_sama = sum(lo <= s < hi for s in skor_sama)
        n_beda = sum(lo <= s < hi for s in skor_beda)
        if n_sama or n_beda:
            baris.append(f"{lo:.2f}-{hi:.2f} | {'#' * n_sama}{'o' * n_beda}")
    return "\n".join(baris)
