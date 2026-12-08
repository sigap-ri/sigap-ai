"""Uji jalur SentenceTransformer asli tanpa download model.

Bikin model BERT mini acak berdimensi 384 di folder sementara, lalu dimuat
lewat pemuat bawaan EmbeddingService. Yang diuji: argumen encode() diterima
versi sentence-transformers yang terpasang, bentuk output, dan normalisasi.
Kualitas embedding TIDAK diuji di sini (model asli dicek lewat
scripts/cek_embedding.py).
"""

import numpy as np
import pytest

st = pytest.importorskip("sentence_transformers")
transformers = pytest.importorskip("transformers")

from sigap_ai.embedding import DIMENSI, EmbeddingService  # noqa: E402

KOSAKATA = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "query", ":", "banjir", "di", "kemang"]


@pytest.fixture(scope="module")
def folder_model_mini(tmp_path_factory):
    folder = tmp_path_factory.mktemp("model_mini")
    hf_dir = folder / "hf"
    hf_dir.mkdir()
    (hf_dir / "vocab.txt").write_text("\n".join(KOSAKATA), encoding="utf-8")

    tokenizer = transformers.BertTokenizerFast(vocab_file=str(hf_dir / "vocab.txt"))
    config = transformers.BertConfig(
        vocab_size=len(KOSAKATA),
        hidden_size=DIMENSI,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=64,
        max_position_embeddings=64,
    )
    transformers.BertModel(config).save_pretrained(hf_dir)
    tokenizer.save_pretrained(hf_dir)

    from sentence_transformers.sentence_transformer.modules import Pooling, Transformer

    transformer = Transformer(str(hf_dir), max_seq_length=32)
    pooling = Pooling(DIMENSI, pooling_mode="mean")
    st.SentenceTransformer(modules=[transformer, pooling]).save(str(folder / "st"))
    return str(folder / "st")


def test_pemuat_bawaan_dengan_sentence_transformer_asli(folder_model_mini):
    svc = EmbeddingService(folder_model_mini, device="cpu", batch_size=2)
    hasil = svc.embed_banyak(["banjir di kemang", "banjir", "kemang"])

    assert len(hasil) == 3
    assert all(len(v) == DIMENSI for v in hasil)
    assert np.linalg.norm(hasil, axis=1) == pytest.approx([1.0, 1.0, 1.0], abs=1e-5)
    # Teks sama menghasilkan vektor sama. Selisih ~1e-9 wajar: padding batch beda
    # waktu teks di-embed sendirian vs bareng teks lain.
    assert svc.embed("banjir") == pytest.approx(hasil[1], abs=1e-6)
