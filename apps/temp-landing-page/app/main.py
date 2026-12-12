"""Optional Python entry point; the coming-soon page also deploys as static files."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Edurima", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "edurima"}


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "dist", html=True), name="website")
