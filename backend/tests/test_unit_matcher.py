import asyncio

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.services import unit_matcher
from app.services.portions import UnitInfo
from app.services.unit_matcher import AliasMatches, UnitMatchError

CATALOG = [
    UnitInfo("katori", "utensil", 150, 120),
    UnitInfo("large katori", "utensil", 250, 200),
    UnitInfo("piece", "count"),
]


@pytest.fixture(autouse=True)
def _reset() -> None:
    yield
    asyncio.run(unit_matcher.close_client())


def stub_claude(monkeypatch: pytest.MonkeyPatch, *matches: dict) -> list:
    """Replace the structured-output runnable; returns the messages it was sent."""
    seen: list = []
    parsed = AliasMatches.model_validate({"matches": list(matches)})

    def fake(messages: list) -> dict:
        seen.append(messages)
        return {"parsed": parsed, "raw": AIMessage(""), "parsing_error": None}

    monkeypatch.setattr(unit_matcher, "_get_matcher", lambda: RunnableLambda(fake))
    return seen


def match(alias: str, unit_name: str, new_unit: dict | None = None) -> dict:
    return {"alias": alias, "unit_name": unit_name, "new_unit": new_unit}


def test_matches_existing_units_and_lists_the_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = stub_claude(monkeypatch, match("bada katora", "Large Katori"))
    result = asyncio.run(
        unit_matcher.match_units(["bada katora"], CATALOG, {"katori": ["bowl", "katoris"]})
    )
    assert result == {"bada katora": CATALOG[1]}
    system, human = seen[0]
    assert "A size word picks the size" in system.content[0]["text"]
    assert "- katori (utensil: 150 ml liquid, 120 g solid; also said as: bowl, katoris)" in (
        human.content
    )
    assert "- piece (count)" in human.content
    assert "- bada katora" in human.content


def test_defines_a_new_unit(monkeypatch: pytest.MonkeyPatch) -> None:
    ladle = {"name": "ladle", "kind": "utensil", "ml_per_unit": 60, "grams_per_unit": 50}
    stub_claude(monkeypatch, match("karchi", "ladle", ladle))
    result = asyncio.run(unit_matcher.match_units(["karchi"], CATALOG, {}))
    assert result == {"karchi": UnitInfo("ladle", "utensil", 60, 50)}


def test_count_unit_amounts_are_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    packet = {"name": "packet", "kind": "count", "ml_per_unit": None, "grams_per_unit": None}
    stub_claude(monkeypatch, match("packet", "packet", packet))
    result = asyncio.run(unit_matcher.match_units(["packet"], CATALOG, {}))
    assert result == {"packet": UnitInfo("packet", "count")}


@pytest.mark.parametrize(
    "bad",
    [
        match("dona", "dona"),
        match(
            "dona",
            "dona",
            {"name": "dona", "kind": "utensil", "ml_per_unit": 100, "grams_per_unit": None},
        ),
        match(
            "dona",
            "dona",
            {"name": "other", "kind": "count", "ml_per_unit": None, "grams_per_unit": None},
        ),
    ],
    ids=["unknown name without definition", "utensil missing an amount", "name mismatch"],
)
def test_bad_new_unit_is_an_error(monkeypatch: pytest.MonkeyPatch, bad: dict) -> None:
    stub_claude(monkeypatch, bad)
    with pytest.raises(UnitMatchError):
        asyncio.run(unit_matcher.match_units(["dona"], CATALOG, {}))


def test_missing_alias_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_claude(monkeypatch, match("bowl", "katori"))
    with pytest.raises(UnitMatchError, match="1 of 2"):
        asyncio.run(unit_matcher.match_units(["bowl", "karchi"], CATALOG, {}))


def test_refusal_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = AIMessage("", response_metadata={"stop_reason": "refusal"})
    result = {"parsed": None, "raw": raw, "parsing_error": ValueError("bad")}
    monkeypatch.setattr(unit_matcher, "_get_matcher", lambda: RunnableLambda(lambda _: result))
    with pytest.raises(UnitMatchError, match="refusal"):
        asyncio.run(unit_matcher.match_units(["bowl"], CATALOG, {}))


def test_request_shape_for_haiku_5_5(monkeypatch: pytest.MonkeyPatch) -> None:
    """Haiku 5.5: no sampling params, no server-side fallback (a fallback list is a 400)."""
    monkeypatch.setattr(unit_matcher.settings, "anthropic_api_key", "sk-test")
    unit_matcher._get_matcher()
    payload = unit_matcher._model._get_request_payload(
        [("human", "hi")],
        output_config={"format": {"type": "json_schema", "schema": {}}},
    )
    assert payload["model"] == "claude-haiku-5-5"
    assert payload["output_config"]["effort"] == "medium"
    assert "fallbacks" not in payload
    assert not any(b.startswith("server-side-fallback") for b in payload.get("betas") or [])
