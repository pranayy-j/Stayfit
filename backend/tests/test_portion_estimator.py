import asyncio

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.services import portion_estimator
from app.services.portion_estimator import PortionEstimationError, Portions


@pytest.fixture(autouse=True)
def _reset() -> None:
    yield
    asyncio.run(portion_estimator.close_client())


def stub_claude(monkeypatch: pytest.MonkeyPatch, *portions: tuple[str, str, float]) -> list:
    """Replace the structured-output runnable; returns the messages it was sent."""
    seen: list = []
    parsed = Portions.model_validate(
        {"portions": [{"food": f, "unit": u, "amount_per_unit": a} for f, u, a in portions]}
    )

    def fake(messages: list) -> dict:
        seen.append(messages)
        return {"parsed": parsed, "raw": AIMessage(""), "parsing_error": None}

    monkeypatch.setattr(portion_estimator, "_get_estimator", lambda: RunnableLambda(fake))
    return seen


def test_returns_amounts_by_food_and_unit(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = stub_claude(monkeypatch, ("roti", "piece", 30), ("poha", "plate", 150), ("x", "y", 1))
    result = asyncio.run(
        portion_estimator.estimate_portions([("roti", "g", "piece"), ("poha", "g", "plate")])
    )
    assert result == {("roti", "piece"): 30, ("poha", "plate"): 150}
    _, human = seen[0]
    assert "- food: roti (measured in g); unit: piece" in human.content


def test_missing_portion_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_claude(monkeypatch, ("roti", "piece", 30))
    with pytest.raises(PortionEstimationError, match="1 of 2"):
        asyncio.run(
            portion_estimator.estimate_portions([("roti", "g", "piece"), ("egg", "g", "piece")])
        )


def test_amount_must_be_positive() -> None:
    with pytest.raises(ValueError):
        Portions.model_validate({"portions": [{"food": "a", "unit": "b", "amount_per_unit": 0}]})
