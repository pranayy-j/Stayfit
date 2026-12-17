import os

import pytest

from app.config import Settings
from app.tracing import configure_tracing

LANGSMITH_VARS = (
    "LANGSMITH_TRACING",
    "LANGSMITH_API_KEY",
    "LANGSMITH_PROJECT",
    "LANGSMITH_HIDE_INPUTS",
    "LANGSMITH_HIDE_OUTPUTS",
)


@pytest.fixture(autouse=True)
def restore_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # monkeypatch puts every variable back after the test, so tracing stays off elsewhere.
    for name in LANGSMITH_VARS:
        monkeypatch.delenv(name, raising=False)


def settings(**values: object) -> Settings:
    return Settings(_env_file=None, **values)


def test_development_traces_in_full() -> None:
    configure_tracing(
        settings(environment="development", langsmith_tracing=True, langsmith_api_key="key")
    )

    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "key"
    assert os.environ["LANGSMITH_PROJECT"] == "stayfit"
    assert os.environ["LANGSMITH_HIDE_INPUTS"] == "false"
    assert os.environ["LANGSMITH_HIDE_OUTPUTS"] == "false"


def test_outside_development_hides_prompts_and_replies() -> None:
    configure_tracing(
        settings(environment="production", langsmith_tracing=True, langsmith_api_key="key")
    )

    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_HIDE_INPUTS"] == "true"
    assert os.environ["LANGSMITH_HIDE_OUTPUTS"] == "true"


@pytest.mark.parametrize(
    "values",
    [
        {"langsmith_tracing": False, "langsmith_api_key": "key"},
        {"langsmith_tracing": True, "langsmith_api_key": None},
    ],
)
def test_off_without_the_flag_or_a_key(values: dict[str, object]) -> None:
    configure_tracing(settings(environment="development", **values))

    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert "LANGSMITH_API_KEY" not in os.environ
