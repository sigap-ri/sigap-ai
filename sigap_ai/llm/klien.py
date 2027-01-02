"""Panggilan Groq dengan structured output strict dan satu kali retry.

Retry sekali untuk timeout/koneksi, 5xx, dan output yang tidak valid. 429 ditunggu sesuai
retry-after (total <= 60 detik) dan tidak dihitung gagal. Gagal dua kali, atau error lain
(400/401), mengembalikan None: siklus lanjut dengan
ai_available=false dan laporan tetap is_relevan null untuk dicoba di siklus berikutnya.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

import groq

from ..config import Settings
from .prompt import SYSTEM_PROMPT, Permintaan
from .skema import JSON_SCHEMA, OutputLLM, validasi

log = logging.getLogger(__name__)
# Limit Groq dihitung per menit; backend memberi 180 detik per siklus (AI_TIMEOUT_MS).
MAKS_TUNGGU_S = 60


class KlienGroq:
    def __init__(
        self,
        client: Any,
        model: str,
        reasoning_effort: str,
        max_completion_tokens: int,
        tidur: Callable[[float], None] = time.sleep,
    ):
        self.client = client
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.max_completion_tokens = max_completion_tokens
        self._tidur = tidur
        self.pemakaian_terakhir: Any = None

    @classmethod
    def dari_settings(cls, s: Settings) -> KlienGroq | None:
        """None kalau GROQ_API_KEY kosong (LLM dilewati)."""
        if s.groq_api_key is None or not s.groq_api_key.get_secret_value():
            return None
        client = groq.Groq(
            api_key=s.groq_api_key.get_secret_value(), timeout=s.llm_timeout_s, max_retries=0
        )
        return cls(client, s.llm_model, s.llm_reasoning_effort, s.llm_max_completion_tokens)

    def _panggil(self, p: Permintaan) -> str:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": p.pesan_user},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "siklus_kota", "strict": True, "schema": JSON_SCHEMA},
            },
            reasoning_effort=self.reasoning_effort,
            include_reasoning=False,
            temperature=0.2,
            max_completion_tokens=self.max_completion_tokens,
        )
        self.pemakaian_terakhir = getattr(resp, "usage", None)
        return resp.choices[0].message.content or ""

    def minta(self, p: Permintaan) -> OutputLLM | None:
        percobaan = 0
        sisa_tunggu = MAKS_TUNGGU_S
        while percobaan < 2:
            percobaan += 1
            try:
                teks = self._panggil(p)
                return validasi(teks, p.laporan_dinilai, p.anggota_per_kejadian, p.semua_kejadian)
            except groq.RateLimitError as e:
                tunggu = _retry_after(e)
                log.warning("Groq 429 (percobaan %d, retry-after %s)", percobaan, tunggu)
                if tunggu is None or tunggu + 2 > sisa_tunggu:
                    return None
                tunggu += 2  # retry-after dibulatkan ke bawah oleh Groq
                sisa_tunggu -= tunggu
                self._tidur(tunggu)
                percobaan -= 1
            except (groq.APIConnectionError, groq.InternalServerError) as e:
                log.warning("Groq gagal (percobaan %d): %s", percobaan, type(e).__name__)
            except groq.APIStatusError as e:
                # Strict mode: output yang tidak cocok schema dibalas 400 json_validate_failed,
                # artinya sama dengan JSON tidak valid, jadi boleh dicoba ulang.
                if _kode_error(e) == "json_validate_failed":
                    log.warning("Output LLM tidak cocok schema (percobaan %d)", percobaan)
                    continue
                log.error("Groq menolak request: HTTP %s", e.status_code)
                return None
            except ValueError as e:
                log.warning("Output LLM tidak valid (percobaan %d): %s", percobaan, str(e)[:300])
        return None


def _kode_error(e: groq.APIStatusError) -> str | None:
    body = e.body if isinstance(e.body, dict) else {}
    err = body.get("error", body)
    return err.get("code") if isinstance(err, dict) else None


def _retry_after(e: groq.RateLimitError) -> float | None:
    try:
        return float(e.response.headers.get("retry-after", ""))
    except ValueError:
        return None
