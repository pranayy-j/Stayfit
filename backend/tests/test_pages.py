import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


@pytest.mark.parametrize(
    ("path", "heading"), [("/", "Log what you eat"), ("/privacy", "Privacy policy")]
)
def test_pages_are_public_html(path: str, heading: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert heading in response.text
    # Every placeholder was filled in.
    assert "$" not in response.text


def test_privacy_policy_shows_the_support_email(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "support_email", "help@example.com")

    text = client.get("/privacy").text

    assert '<a href="mailto:help@example.com">help@example.com</a>' in text
    assert "coming soon" not in text


def test_without_a_support_email_the_pages_say_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "support_email", None)

    text = client.get("/").text

    assert "Contact details will be added here soon." in text
    assert "mailto:" not in text


def test_support_email_is_escaped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "support_email", 'x"><script>@example.com')

    text = client.get("/privacy").text

    assert "<script>" not in text


def test_pages_stay_out_of_the_api_docs() -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert "/" not in paths
    assert "/privacy" not in paths
