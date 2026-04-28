import httpx
import logging

from fastapi import FastAPI
from contextlib import asynccontextmanager

from app.endpoints import ingest, search

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient()
    yield
    await app.state.http_client.aclose()

app = FastAPI(title="MaMpfsearch API", lifespan=lifespan)

app.include_router(search.router, prefix="/search", tags=["search"])
