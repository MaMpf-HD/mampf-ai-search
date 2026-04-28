# inspired by: https://github.com/fastapi/full-stack-fastapi-template/blob/master/backend/app/api/deps.py

import httpx
from fastapi import Request

def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client