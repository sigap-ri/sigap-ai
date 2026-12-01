import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from sigap_ai.enums import Urgensi, urgensi_max
from sigap_ai.kontrak import VERSI_KONTRAK, SiklusRequest, SiklusResponse

FIXTURES = Path(__file__).parent / "fixtures"


def _muat(nama: str) -> dict:
    return json.loads((FIXTURES / nama).read_text(encoding="utf-8"))


def test_fixture_request_valid():
    req = SiklusRequest.model_validate(_muat("siklus_request.json"))
    assert req.versi_kontrak == VERSI_KONTRAK
    assert req.laporan_baru[0].embedding is None
    assert len(req.kejadian_aktif[0].embedding) == 384


def test_fixture_response_valid_dan_bolak_balik_json():
    data = _muat("siklus_response.json")
    res = SiklusResponse.model_validate(data)
    assert res.ringkasan is not None
    ulang = json.loads(res.model_dump_json())
    assert SiklusResponse.model_validate(ulang) == res


@pytest.mark.parametrize(
    "ubah",
    [
        lambda d: d.update(versi_kontrak="2"),
        lambda d: d.update(wilayah_id=6),
        lambda d: d.update(waktu_siklus="2026-12-01T07:00:00"),
        lambda d: d["laporan_baru"][1].update(embedding=[0.1] * 383),
        lambda d: d["laporan_baru"][0].update(id="bukan-uuid"),
        lambda d: d["laporan_baru"][0].update(kategori="banjir"),
        lambda d: d["kejadian_aktif"][0].update(field_asing=1),
    ],
)
def test_request_salah_ditolak(ubah):
    data = copy.deepcopy(_muat("siklus_request.json"))
    ubah(data)
    with pytest.raises(ValidationError):
        SiklusRequest.model_validate(data)


def test_judul_maks_150():
    data = _muat("siklus_response.json")
    data["kejadian"][0]["judul"] = "x" * 151
    with pytest.raises(ValidationError):
        SiklusResponse.model_validate(data)


def test_urgensi_max_mengikuti_urutan():
    assert urgensi_max([Urgensi.SEDANG, Urgensi.DARURAT, Urgensi.RENDAH]) == Urgensi.DARURAT
    with pytest.raises(ValueError):
        urgensi_max([])
