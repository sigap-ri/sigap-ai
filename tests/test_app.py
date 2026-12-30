"""Tahap 4: endpoint Gradio `siklus` (token, validasi kontrak, error). Tanpa model dan jaringan."""

import json
from types import SimpleNamespace

import gradio as gr
import pytest
from pydantic import SecretStr

import app
from sigap_ai.config import Settings
from sigap_ai.kontrak import SiklusResponse
from tests.test_llm_siklus import FIXTURE, embed_kejadian

EMBED_ASLI = app.embed  # fixture di bawah mengganti app.embed


@pytest.fixture(autouse=True)
def tanpa_model_dan_groq(monkeypatch):
    s = Settings(_env_file=None, ai_service_token=SecretStr("rahasia"))
    monkeypatch.setattr(app, "settings", s)
    monkeypatch.setattr(app, "embed", embed_kejadian)
    monkeypatch.setattr(app, "klien_llm", None)


def minta(auth: str | None = "Bearer rahasia"):
    return SimpleNamespace(headers={"authorization": auth} if auth else {})


def data() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_sukses_kembalikan_response_sesuai_kontrak():
    res = SiklusResponse.model_validate(app.siklus(data(), minta()))
    assert res.kejadian and not res.ai_available  # tanpa Groq


@pytest.mark.parametrize("auth", [None, "Bearer salah", "rahasia"])
def test_token_salah_ditolak(auth):
    with pytest.raises(gr.Error, match="Token"):
        app.siklus(data(), minta(auth))


def test_token_kosong_tidak_dicek(monkeypatch):
    monkeypatch.setattr(app, "settings", Settings(_env_file=None, ai_service_token=None))
    assert app.siklus(data(), minta(None))["versi_kontrak"] == "1"


def test_request_tidak_sesuai_kontrak():
    with pytest.raises(gr.Error, match="kontrak"):
        app.siklus({"versi_kontrak": "2"}, minta())


def test_error_internal_tidak_bocor(monkeypatch):
    def rusak(_):
        raise RuntimeError("detail internal")

    monkeypatch.setattr(app, "embed", rusak)
    with pytest.raises(gr.Error) as e:
        app.siklus(data(), minta())
    assert "detail internal" not in str(e.value)


@pytest.mark.parametrize(("device", "jalur"), [("cpu", "cpu"), ("cuda", "gpu")])
def test_kuota_gpu_hanya_dipakai_saat_cuda(monkeypatch, device, jalur):
    monkeypatch.setattr(app, "settings", Settings(_env_file=None, embed_device=device))
    monkeypatch.setattr(app.embedding, "embed_banyak", lambda _: "cpu")
    monkeypatch.setattr(app, "embed_gpu", lambda _: "gpu")
    assert EMBED_ASLI(["banjir"]) == jalur
