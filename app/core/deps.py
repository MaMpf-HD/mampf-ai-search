# inspired by: https://github.com/fastapi/full-stack-fastapi-template/blob/master/backend/app/api/deps.py
from __future__ import annotations
from fastapi import Depends

from sqlalchemy.engine.base import Engine
from rq import Queue
from fastapi import Request

from sqlmodel import Session

from app.services.embedding import get_embedding_client


def get_openai_client():
    return get_embedding_client()

def get_redis_connection(request: Request):
    return request.app.state.redis_conn

def get_transcription_queue(request: Request) -> Queue:
    return request.app.state.transcription_queue

def get_database_engine(request: Request) -> Engine:
    return request.app.state.database_engine

def get_database_session(engine: Engine = Depends(get_database_engine)):
    with Session(engine) as session:
        yield session