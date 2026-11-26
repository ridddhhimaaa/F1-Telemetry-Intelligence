"""
F1 Telemetry Intelligence: FastAPI Application Entrypoint
Unified Backend API serving Race, Driver, Telemetry, SQL Marts, Spark,
Streaming Infrastructure, and ML Readiness data.
"""

import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routes import (
    health,
    race,
    drivers,
    telemetry,
    analytics,
    spark,
    streaming,
    ml,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(
    title="F1 Telemetry Intelligence Dashboard API",
    description="Unified analytical and streaming telemetry intelligence platform for the 2024 Abu Dhabi Grand Prix.",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# Narrow CORS configuration for browser dashboard security
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception on {request.url}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "InternalServerError", "message": str(exc), "path": str(request.url)},
    )


# Include Routers
app.include_router(health.router, prefix="/api")
app.include_router(race.router, prefix="/api")
app.include_router(drivers.router, prefix="/api")
app.include_router(telemetry.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(spark.router, prefix="/api")
app.include_router(streaming.router, prefix="/api")
app.include_router(ml.router, prefix="/api")


@app.get("/")
def read_root():
    return {
        "project": "F1 Telemetry Intelligence Dashboard API",
        "version": "1.0.0",
        "docs": "/api/docs",
        "health": "/api/health",
        "status": "OPERATIONAL",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api.main:app", host="127.0.0.1", port=8000, reload=True)
