"""Turn on LangSmith tracing of LangChain / LangGraph calls from the app's settings."""

import os

from app.config import Settings


def configure_tracing(settings: Settings) -> None:
    """Export the LangSmith settings to the environment, where LangChain reads them.

    pydantic-settings reads .env but doesn't export it, so without this nothing is traced.
    Outside development, traces keep model, tokens and latency but no prompts or replies:
    those hold users' transcripts and food logs.
    """
    enabled = settings.langsmith_tracing and bool(settings.langsmith_api_key)
    os.environ["LANGSMITH_TRACING"] = "true" if enabled else "false"
    if not enabled:
        return
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key or ""
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    hide = "false" if settings.environment == "development" else "true"
    os.environ["LANGSMITH_HIDE_INPUTS"] = hide
    os.environ["LANGSMITH_HIDE_OUTPUTS"] = hide
