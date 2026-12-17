import asyncio

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.services import food_matcher
from app.services.food_matcher import FoodMatches, FoodMatchingError

CANDIDATES = {
    "fulka": {"roti": ["roti", "chapati", "phulka"], "paratha": ["paratha"]},
    "kela": {"banana": ["banana", "bananas"]},
}


@pytest.fixture(autouse=True)
def _reset() -> None:
    yield
    asyncio.run(food_matcher.close_client())


def stub_claude(monkeypatch: pytest.MonkeyPatch, *matches: tuple[str, str | None]) -> list:
    """Replace the structured-output runnable; returns the messages it was sent."""
    seen: list = []
    parsed = FoodMatches.model_validate({"matches": [{"food": f, "match": m} for f, m in matches]})

    def fake(messages: list) -> dict:
        seen.append(messages)
        return {"parsed": parsed, "raw": AIMessage(""), "parsing_error": None}

    monkeypatch.setattr(food_matcher, "_get_matcher", lambda: RunnableLambda(fake))
    return seen


def test_returns_matches_and_lists_candidates_with_their_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = stub_claude(monkeypatch, ("fulka", "roti"), ("kela", None))
    result = asyncio.run(food_matcher.match_foods(CANDIDATES))
    assert result == {"fulka": "roti", "kela": None}
    system, human = seen[0]
    assert "When unsure, answer null" in system.content[0]["text"]
    assert (
        "New food: fulka\nCandidates:\n- roti (also: chapati, phulka)\n- paratha" in human.content
    )


def test_a_match_outside_the_candidates_is_no_match(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_claude(monkeypatch, ("fulka", "naan"), ("kela", "banana"))
    assert asyncio.run(food_matcher.match_foods(CANDIDATES)) == {"fulka": None, "kela": "banana"}


def test_missing_food_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_claude(monkeypatch, ("fulka", "roti"))
    with pytest.raises(FoodMatchingError, match="1 of 2"):
        asyncio.run(food_matcher.match_foods(CANDIDATES))


def test_refusal_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = AIMessage("", response_metadata={"stop_reason": "refusal"})
    result = {"parsed": None, "raw": raw, "parsing_error": ValueError("bad")}
    monkeypatch.setattr(food_matcher, "_get_matcher", lambda: RunnableLambda(lambda _: result))
    with pytest.raises(FoodMatchingError, match="refusal"):
        asyncio.run(food_matcher.match_foods(CANDIDATES))


def test_request_shape_for_haiku_5_5(monkeypatch: pytest.MonkeyPatch) -> None:
    """Haiku 5.5: no sampling params, no server-side fallback (a fallback list is a 400)."""
    monkeypatch.setattr(food_matcher.settings, "anthropic_api_key", "sk-test")
    food_matcher._get_matcher()
    payload = food_matcher._model._get_request_payload(
        [("human", "hi")],
        output_config={"format": {"type": "json_schema", "schema": {}}},
    )
    assert payload["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in payload
    assert "temperature" not in payload
