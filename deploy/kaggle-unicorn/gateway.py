"""Loopback-only gateway. The notebook exposes only this application to the tunnel."""
from contextlib import asynccontextmanager

import app as media
import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from starlette.responses import StreamingResponse

LLAMA = 'http://127.0.0.1:8001'
REQUEST_HEADERS = {'authorization', 'content-type', 'content-length', 'accept', 'accept-encoding'}
RESPONSE_HEADERS = {'content-type', 'content-encoding', 'cache-control', 'retry-after', 'www-authenticate'}


def create_app(transport=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.media = {'asr': 'pending', 'ocr': 'pending'}
        async with (media.lifespan(app), httpx.AsyncClient(
            base_url=LLAMA, transport=transport, trust_env=False, follow_redirects=False,
            timeout=httpx.Timeout(180, connect=3),
        ) as client):
            app.state.llama = client
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.post('/asr')
    @app.post('/ocr')
    async def recognize(request: Request):
        feature = request.url.path[1:]
        try:
            result = await (media.asr if feature == 'asr' else media.ocr)(request)
        except HTTPException as exc:
            if exc.status_code == 503 and app.state.media[feature] != 'ok':
                app.state.media[feature] = 'unavailable'
            raise
        app.state.media[feature] = 'ok'
        return result

    @app.get('/health')
    async def health(request: Request, response: Response):
        media.authorize(request)
        response.headers['Cache-Control'] = 'no-store'
        try:
            result = await app.state.llama.get('/health', headers={'Authorization': request.headers['authorization']},
                                               timeout=3)
            data = result.json() if result.status_code == 200 else None
            llm = 'ok' if isinstance(data, dict) and data.get('status') == 'ok' else 'unavailable'
        except (httpx.HTTPError, ValueError):
            llm = 'unavailable'
        parts = {'llm': llm, **app.state.media}
        status = 'ok' if all(state == 'ok' for state in parts.values()) else 'degraded'
        return {'status': status, **parts}

    @app.api_route('/v1/{path:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'])
    async def proxy(request: Request, path: str):
        media.authorize(request)
        # Keep the destination fixed and prevent URL normalization from escaping /v1.
        if '\\' in path or any(part in {'.', '..'} for part in path.split('/')):
            raise HTTPException(400, 'Đường dẫn LLM không hợp lệ.')
        headers = {k: v for k, v in request.headers.items() if k in REQUEST_HEADERS}
        headers.setdefault('accept-encoding', 'identity')
        content = request.stream() if request.method not in {'GET', 'HEAD'} else None
        url = httpx.URL(LLAMA).copy_with(path='/v1/' + path, query=request.scope['query_string'])
        upstream = app.state.llama.build_request(request.method, url, headers=headers, content=content)
        try:
            result = await app.state.llama.send(upstream, stream=True)
        except httpx.TimeoutException:
            raise HTTPException(504, 'LLM chưa phản hồi.') from None
        except httpx.HTTPError:
            raise HTTPException(502, 'Không kết nối được LLM.') from None
        headers = {k: v for k, v in result.headers.items() if k in RESPONSE_HEADERS}
        if result.is_stream_consumed:  # in-memory responses from test transports
            await result.aclose()
            headers.pop('content-encoding', None)
            return Response(result.content, status_code=result.status_code, headers=headers)

        async def stream():
            try:
                async for chunk in result.aiter_raw():
                    yield chunk
            finally:
                await result.aclose()

        return StreamingResponse(stream(), status_code=result.status_code, headers=headers)

    return app


app = create_app()
