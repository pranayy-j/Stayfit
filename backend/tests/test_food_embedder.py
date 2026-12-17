import asyncio
from types import SimpleNamespace

import pytest
from voyageai.error import RateLimitError

from app.services import food_embedder
from app.services.food_embedder import EmbeddingError


@pytest.fixture(autouse=True)
def _reset() -> None:
    yield
    asyncio.run(food_embedder.close_client())


class FakeClient:
    def __init__(self, result=None, error: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self.result, self.error = result, error

    async def embed(self, texts: list[str], **kw) -> SimpleNamespace:
        self.calls.append({"texts": texts, **kw})
        if self.error:
            raise self.error
        return self.result or SimpleNamespace(embeddings=[[0.1] * 1024 for _ in texts])


def use(monkeypatch: pytest.MonkeyPatch, client: FakeClient) -> FakeClient:
    monkeypatch.setattr(food_embedder, "_get_client", lambda: client)
    return client


def test_queries_and_names_use_their_input_types(monkeypatch: pytest.MonkeyPatch) -> None:
    client = use(monkeypatch, FakeClient())
    asyncio.run(food_embedder.embed_queries(["fulka"]))
    asyncio.run(food_embedder.embed_names(["roti", "chapati"]))
    assert [(c["texts"], c["input_type"]) for c in client.calls] == [
        (["fulka"], "query"),
        (["roti", "chapati"], "document"),
    ]
    assert {(c["model"], c["output_dimension"]) for c in client.calls} == {("voyage-4", 1024)}


def test_nothing_to_embed_makes_no_call(monkeypatch: pytest.MonkeyPatch) -> None:
    client = use(monkeypatch, FakeClient())
    assert asyncio.run(food_embedder.embed_names([])) == []
    assert client.calls == []


def test_api_error_is_embedding_error(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, FakeClient(error=RateLimitError("slow down")))
    with pytest.raises(EmbeddingError, match="RateLimitError"):
        asyncio.run(food_embedder.embed_queries(["fulka"]))


def test_missing_embeddings_are_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, FakeClient(result=SimpleNamespace(embeddings=[[0.1] * 1024])))
    with pytest.raises(EmbeddingError, match="1 of 2"):
        asyncio.run(food_embedder.embed_names(["roti", "chapati"]))


def test_missing_api_key_is_embedding_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(food_embedder.settings, "voyage_api_key", None)
    with pytest.raises(EmbeddingError, match="not configured"):
        asyncio.run(food_embedder.embed_queries(["fulka"]))
