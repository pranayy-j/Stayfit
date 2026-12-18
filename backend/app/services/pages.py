"""The public web pages (homepage, privacy policy), filled in from app/pages."""

import html
from functools import cache
from pathlib import Path
from string import Template

from app.config import settings

PAGES_DIR = Path(__file__).resolve().parents[1] / "pages"


@cache
def _template(name: str) -> Template:
    return Template((PAGES_DIR / f"{name}.html").read_text(encoding="utf-8"))


def _contact_values(support_email: str | None) -> dict[str, str]:
    """The contact wording, with the support email when one is configured."""
    if not support_email:
        return {
            "contact_line": "Contact details coming soon",
            "contact_sentence": "Contact details will be added here soon.",
            "request_sentence": "Contact details for requests will be added here soon.",
        }
    email = html.escape(support_email)
    link = f'<a href="mailto:{email}">{email}</a>'
    return {
        "contact_line": link,
        "contact_sentence": f"Questions or requests: {link}.",
        "request_sentence": f"Email {link} from the address you signed in with.",
    }


def render_page(name: str, title: str) -> str:
    """The full HTML of a page in app/pages, inside the shared layout."""
    values = _contact_values(settings.support_email)
    content = _template(name).substitute(values)
    return _template("layout").substitute(values, title=html.escape(title), content=content)
