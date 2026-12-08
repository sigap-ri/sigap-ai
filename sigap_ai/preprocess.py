"""Preprocessing ringan untuk teks laporan.

Sengaja TIDAK melakukan lowercase, hapus stopword, stemming, hapus tanda baca,
atau hapus angka. e5 dilatih dari kalimat utuh, jadi kata seperti "tidak" dan
angka seperti "50 cm" ikut membawa makna.
"""

import re
import unicodedata

_SPASI = re.compile(r"\s+")

# Kategori Unicode yang dibuang: format (zero-width, soft hyphen, BOM),
# private use, unassigned, dan surrogate.
_KATEGORI_DIBUANG = frozenset({"Cf", "Co", "Cn", "Cs"})


def bersihkan_teks(teks: str | None, max_chars: int = 1000) -> str:
    """Rapikan teks laporan tanpa mengubah maknanya.

    Langkah: normalisasi Unicode NFKC, ganti karakter kontrol (newline, tab)
    dengan spasi, buang karakter tak terlihat, rapikan spasi, lalu potong
    ke max_chars. Mengembalikan string kosong kalau tidak ada isinya.
    """
    if max_chars < 1:
        raise ValueError("max_chars minimal 1")
    if not teks:
        return ""

    teks = unicodedata.normalize("NFKC", teks)
    teks = "".join(_bersihkan_karakter(ch) for ch in teks)
    teks = _SPASI.sub(" ", teks).strip()
    return potong_teks(teks, max_chars)


def potong_teks(teks: str, max_chars: int) -> str:
    """Potong teks ke max_chars, sebisa mungkin di batas kata."""
    if len(teks) <= max_chars:
        return teks
    potongan = teks[:max_chars]
    spasi_terakhir = potongan.rfind(" ")
    # Mundur ke batas kata hanya kalau yang terbuang tidak lebih dari 20%.
    if spasi_terakhir >= max_chars * 0.8:
        potongan = potongan[:spasi_terakhir]
    return potongan.rstrip()


def _bersihkan_karakter(ch: str) -> str:
    kategori = unicodedata.category(ch)
    if kategori == "Cc":
        return " "
    if kategori in _KATEGORI_DIBUANG:
        return ""
    return ch
