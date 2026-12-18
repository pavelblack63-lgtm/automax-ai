"""FastAPI application entrypoint for AutoMAX AI."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os

app = FastAPI(
    title="AutoMAX AI",
    version="2.0.0",
    description="Platform for multi-tenant automotive service booking",
)
from app.security.middleware import RateLimitMiddleware
app.add_middleware(RateLimitMiddleware, requests_per_minute=120)

cors_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

from app.api.v1_router import router
app.include_router(router)

