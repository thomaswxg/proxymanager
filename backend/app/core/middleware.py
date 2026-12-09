from fastapi import Request


async def request_id_middleware(request: Request, call_next):
    import uuid

    request.state.request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["x-request-id"] = request.state.request_id
    return response
