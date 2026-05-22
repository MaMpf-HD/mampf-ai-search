# inspired by: https://github.com/fastapi/full-stack-fastapi-template/blob/master/backend/app/api/deps.py
from __future__ import annotations
from typing import TYPE_CHECKING
from fastapi import Depends

if TYPE_CHECKING:
    from openai import OpenAI
    from fastapi import Request
    from sqlalchemy.engine.base import Engine
    from rq import Queue

from sqlmodel import Session

def get_openai_client(request: Request) -> OpenAI:
    return request.app.state.openai_client

def get_redis_connection(request: Request):
    return request.app.state.redis_conn

def get_transcription_queue(request: Request) -> Queue:
    return request.app.state.transcription_queue

def get_database_engine(request: Request) -> Engine:
    return request.app.state.database_engine

def get_database_session(engine: Engine = Depends(get_database_engine)):
    with Session(engine) as session:
        yield session