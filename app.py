"""Hugging Face Space: endpoint Gradio `siklus` yang dipanggil backend (lihat docs/KONTRAK.md).

Backend: POST /gradio_api/call/siklus {"data": [SiklusRequest]} -> event_id, lalu GET stream SSE
sampai `event: complete` dengan data [SiklusResponse]. gr.Error muncul di backend sebagai
`event: error`.
"""

from __future__ import annotations

import hmac
import logging

import gradio as gr
from pydantic import ValidationError

from sigap_ai.config import get_settings
from sigap_ai.embedding import EmbeddingService
from sigap_ai.kontrak import SiklusRequest
from sigap_ai.llm.klien import KlienGroq
from sigap_ai.siklus import jalankan_siklus

try:
    import spaces  # hanya ada di Hugging Face Space

    gpu = spaces.GPU(duration=30)
except ImportError:

    def gpu(f):
        return f


log = logging.getLogger("sigap_ai.app")
settings = get_settings()
embedding = EmbeddingService.dari_settings(settings)
klien_llm = KlienGroq.dari_settings(settings)


@gpu
def embed_gpu(teks: list[str]) -> list[list[float]]:
    # Hanya embedding yang pakai GPU; panggilan Groq di luar supaya kuota ZeroGPU tidak habis.
    # Tetap didaftarkan walau EMBED_DEVICE=cpu: Space ZeroGPU butuh minimal satu fungsi GPU.
    return embedding.embed_banyak(teks)


def embed(teks: list[str]) -> list[list[float]]:
    # Mode cpu tidak lewat embed_gpu: memanggilnya saja sudah memotong kuota GPU per pemanggil.
    if settings.embed_device == "cpu":
        return embedding.embed_banyak(teks)
    return embed_gpu(teks)


def token_valid(authorization: str | None) -> bool:
    if settings.ai_service_token is None or not settings.ai_service_token.get_secret_value():
        return True
    diharapkan = f"Bearer {settings.ai_service_token.get_secret_value()}"
    return hmac.compare_digest((authorization or "").encode(), diharapkan.encode())


def siklus(data: dict, request: gr.Request) -> dict:
    if not token_valid(request.headers.get("authorization")):
        raise gr.Error("Token tidak valid")
    try:
        req = SiklusRequest.model_validate(data)
    except ValidationError as e:
        raise gr.Error(f"Request tidak sesuai kontrak: {str(e)[:500]}") from None
    try:
        res = jalankan_siklus(req, embed, klien_llm, settings)
    except Exception:
        log.exception("Siklus gagal (wilayah %s)", req.wilayah_id)
        raise gr.Error("Siklus gagal di layanan AI") from None
    return res.model_dump(mode="json")


with gr.Blocks(title="Sigap RI AI") as demo:
    gr.Markdown("Layanan AI Sigap RI. Dipakai backend lewat API `siklus`, bukan untuk umum.")
    masuk = gr.JSON(label="SiklusRequest")
    keluar = gr.JSON(label="SiklusResponse")
    gr.Button("Jalankan").click(siklus, masuk, keluar, api_name="siklus")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    embedding.muat()  # muat model saat start (ZeroGPU butuh model dimuat di proses utama)
    demo.queue(default_concurrency_limit=1).launch(show_error=False)
