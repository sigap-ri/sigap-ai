"""EmbeddingService: ubah deskripsi laporan jadi vektor 384 dimensi.

Model: intfloat/multilingual-e5-small lewat sentence-transformers
(mean pooling, lalu dinormalisasi). Teks diberi awalan "query: " karena
membandingkan laporan dengan laporan adalah tugas simetris.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from typing import Any, Protocol

import numpy as np

from .config import Settings
from .preprocess import bersihkan_teks

AWALAN_E5 = "query: "
DIMENSI = 384


class Encoder(Protocol):
    """Bagian dari SentenceTransformer yang dipakai di sini."""

    def encode(self, inputs: list[str], **kwargs: Any) -> np.ndarray: ...


class TeksKosongError(ValueError):
    """Deskripsi kosong setelah dibersihkan, jadi tidak bisa di-embed."""

    def __init__(self, indeks: int):
        super().__init__(f"Teks ke-{indeks} kosong setelah dibersihkan")
        self.indeks = indeks


def _muat_sentence_transformer(nama_model: str, device: str) -> Encoder:
    # Import ditunda karena berat (torch). Test tidak perlu memuatnya.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(nama_model, device=device)


class EmbeddingService:
    def __init__(
        self,
        nama_model: str,
        device: str = "cpu",
        batch_size: int = 32,
        max_chars: int = 1000,
        pemuat: Callable[[str, str], Encoder] = _muat_sentence_transformer,
    ):
        self.nama_model = nama_model
        self.device = device
        self.batch_size = batch_size
        self.max_chars = max_chars
        self._pemuat = pemuat
        self._model: Encoder | None = None
        self._kunci = threading.Lock()

    @classmethod
    def dari_settings(cls, settings: Settings) -> EmbeddingService:
        return cls(
            nama_model=settings.embed_model,
            device=settings.embed_device,
            batch_size=settings.embed_batch_size,
            max_chars=settings.embed_max_chars,
        )

    @property
    def sudah_dimuat(self) -> bool:
        return self._model is not None

    def muat(self) -> Encoder:
        """Muat model sekali saja. Aman dipanggil dari beberapa thread."""
        if self._model is None:
            with self._kunci:
                if self._model is None:
                    self._model = self._pemuat(self.nama_model, self.device)
        return self._model

    def siapkan_input(self, teks: str | None, indeks: int = 0) -> str:
        """Teks yang benar-benar masuk ke model: dibersihkan, lalu diberi awalan."""
        bersih = bersihkan_teks(teks, self.max_chars)
        if not bersih:
            raise TeksKosongError(indeks)
        return AWALAN_E5 + bersih

    def embed_banyak(self, daftar_teks: Sequence[str | None]) -> list[list[float]]:
        """Embed beberapa teks sekaligus. Urutan output sama dengan input."""
        if len(daftar_teks) == 0:
            return []
        inputs = [self.siapkan_input(t, i) for i, t in enumerate(daftar_teks)]
        hasil = self.muat().encode(
            inputs,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        hasil = np.asarray(hasil, dtype=np.float64)
        if hasil.shape != (len(inputs), DIMENSI):
            raise RuntimeError(
                f"Bentuk output model {hasil.shape}, seharusnya ({len(inputs)}, {DIMENSI}). "
                "Cek EMBED_MODEL."
            )
        return hasil.tolist()

    def embed(self, teks: str | None) -> list[float]:
        return self.embed_banyak([teks])[0]
