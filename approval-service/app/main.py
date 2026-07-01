import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import settings
from app.routers import approvals, health

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = FastAPI(title="approval-service", version="1.0.0", docs_url="/docs")

app.include_router(health.router)
app.include_router(approvals.router)


@app.exception_handler(Exception)
async def _unhandled(_request, exc: Exception):
    logging.getLogger("approval").exception("Unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
