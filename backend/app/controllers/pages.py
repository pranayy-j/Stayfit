from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.services.pages import render_page

# Public web pages for people, not the app: no JSON response model, kept out of the API docs.
router = APIRouter(tags=["pages"], include_in_schema=False)


@router.get("/", response_class=HTMLResponse)
def homepage() -> str:
    return render_page("home", "StayFit: log what you eat by voice")


@router.get("/privacy", response_class=HTMLResponse)
def privacy_policy() -> str:
    return render_page("privacy", "StayFit privacy policy")
