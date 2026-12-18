from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.controllers import admin, auth, food_log, health, pages, usage, voice_update
from app.db import async_engine
from app.services import (
    eating_classifier,
    food_embedder,
    food_extractor,
    food_matcher,
    nutrition_estimator,
    portion_estimator,
    unit_matcher,
)
from app.tracing import configure_tracing

configure_tracing(settings)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await eating_classifier.close_client()
    await food_extractor.close_client()
    await food_matcher.close_client()
    await food_embedder.close_client()
    await nutrition_estimator.close_client()
    await unit_matcher.close_client()
    await portion_estimator.close_client()
    await async_engine.dispose()


app = FastAPI(title="StayFit API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    # Explicit origins, not "*": browsers only send the auth cookies to allowed origins.
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(voice_update.router)
app.include_router(food_log.router)
app.include_router(usage.router)
app.include_router(admin.router)
app.include_router(pages.router)
