"""Cek LLM Groq asli pakai fixture: output, token, latensi. Butuh GROQ_API_KEY dan internet.

Pakai:
    python -m scripts.cek_llm                                   # model dari LLM_MODEL
    python -m scripts.cek_llm openai/gpt-oss-120b openai/gpt-oss-20b

Embedding yang null di fixture diisi vektor palsu (deterministik), jadi model embedding tidak
perlu didownload; yang dicek di sini hanya LLM.
"""

import hashlib
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np

from sigap_ai.config import get_settings
from sigap_ai.kontrak import SiklusRequest
from sigap_ai.llm.klien import KlienGroq
from sigap_ai.siklus import jalankan_siklus

FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "siklus_request.json"


def embed_palsu(teks: list[str]) -> list[list[float]]:
    hasil = []
    for t in teks:
        seed = int(hashlib.sha256(t.encode()).hexdigest()[:8], 16)
        v = np.random.default_rng(seed).normal(size=384)
        hasil.append((v / np.linalg.norm(v)).tolist())
    return hasil


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows cp1252 gagal di karakter LLM
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    s = get_settings()
    klien = KlienGroq.dari_settings(s)
    if klien is None:
        sys.exit("GROQ_API_KEY kosong di .env")
    req = SiklusRequest.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    for model in sys.argv[1:] or [s.llm_model]:
        klien.model = model
        print(f"\n=== {model} (reasoning_effort={klien.reasoning_effort}) ===")
        t0 = time.perf_counter()
        res = jalankan_siklus(req, embed_palsu, klien, s)
        print(f"Latensi siklus: {time.perf_counter() - t0:.1f} s, ai_available={res.ai_available}")
        u = klien.pemakaian_terakhir
        if u is not None:
            print(f"Token: prompt {u.prompt_tokens}, completion {u.completion_tokens}")
        ringkas = {
            "laporan": [lh.model_dump(mode="json", exclude={"embedding"}) for lh in res.laporan],
            "kejadian": [
                k.model_dump(mode="json", include={"id", "baru", "judul", "kronologi", "is_marker"})
                for k in res.kejadian
            ],
            "ringkasan": res.ringkasan.model_dump(mode="json") if res.ringkasan else None,
        }
        print(json.dumps(ringkas, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
