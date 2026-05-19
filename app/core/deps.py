# inspired by: https://github.com/fastapi/full-stack-fastapi-template/blob/master/backend/app/api/deps.py

from openai import AsyncOpenAI
from fastapi import Request
from rq import Queue

def get_openai_client(request: Request) -> AsyncOpenAI:
    return request.app.state.openai_client

def get_redis_connection(request: Request):
    return request.app.state.redis_conn

def get_transcription_queue(request: Request) -> Queue:
    return request.app.state.transcription_queue

def get