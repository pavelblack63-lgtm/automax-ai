"""FastAPI application entrypoint for AutoMAX AI."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="AutoMAX AI",
    version="2.0.0",
    description="Platform for multi-tenant automotive service booking",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

from app.api.v1_router import router
app.include_router(router)

