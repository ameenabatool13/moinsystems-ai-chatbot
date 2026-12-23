"""Offline tests for the local embedding provider. A stub replaces the real model."""

from types import SimpleNamespace

import numpy as np
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.rag import embeddings, local_embeddings


def settings(provider="local", dim=3):
    return SimpleNamespace(embedding_provider=provider, embedding_dim=dim, embedding_model="stub-model", embedding_cache_dir="")


def test_local_provider_returns_vectors_in_order(monkeypatch):
    monkeypatch.setattr(embeddings, "get_settings", lambda: settings())
    monkeypatch.setattr(local_embeddings, "local_embeddings", lambda texts: [[float(len(t)), 0.0, 1.0] for t in texts])
    assert embeddings.embed_texts(["a", "bb"]) == [[1.0, 0.0, 1.0], [2.0, 0.0, 1.0]]


def test_wrong_dimension_is_rejected(monkeypatch):
    monkeypatch.setattr(embeddings, "get_settings", lambda: settings(dim=4))
    monkeypatch.setattr(local_embeddings, "local_embeddings", lambda texts: [[0.1, 0.2, 0.3] for _ in texts])
    with pytest.raises(embeddings.EmbeddingError, match="3 dimensions, expected 4"):
        embeddings.embed_texts(["hello"])


def test_missing_fastembed_gives_clear_error(monkeypatch):
    def boom(texts):
        raise ImportError("no module named fastembed")

    monkeypatch.setattr(embeddings, "get_settings", lambda: settings())
    monkeypatch.setattr(local_embeddings, "local_embeddings", boom)
    with pytest.raises(embeddings.EmbeddingError, match="fastembed is not installed"):
        embeddings.embed_texts(["hello"])


def test_unexpected_error_reports_only_the_type(monkeypatch):
    def boom(texts):
        raise RuntimeError("secret path C:\\private\\model")

    monkeypatch.setattr(embeddings, "get_settings", lambda: settings())
    monkeypatch.setattr(local_embeddings, "local_embeddings", boom)
    with pytest.raises(embeddings.EmbeddingError) as info:
        embeddings.embed_texts(["hello"])
    assert "RuntimeError" in str(info.value) and "private" not in str(info.value)


def test_numpy_vectors_become_plain_float_lists(monkeypatch):
    class FakeModel:
        def embed(self, texts):
            return (np.array([0.5, 0.25, 0.125], dtype=np.float32) for _ in texts)

    local_embeddings._load_model.cache_clear()
    monkeypatch.setattr(local_embeddings, "get_settings", lambda: settings())
    monkeypatch.setattr(local_embeddings, "_load_model", lambda name, cache: FakeModel())
    vectors = local_embeddings.local_embeddings(["x", "y"])
    assert vectors == [[0.5, 0.25, 0.125], [0.5, 0.25, 0.125]]
    assert all(type(v) is float for v in vectors[0])


def test_migrations_have_a_single_head_and_the_new_one_is_it():
    heads = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
    assert heads == ["day8_embedding_dim_384"]
