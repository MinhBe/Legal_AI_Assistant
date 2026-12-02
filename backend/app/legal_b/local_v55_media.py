"""Mount the shared voice and forms routers under V5.5's loopback identities."""
import json
import os
from functools import cache
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from starlette.requests import HTTPConnection


def forms_model():
    from langchain_core.runnables import RunnableLambda

    from app.agentic_demo.forms.api import _model
    from app.agentic_demo.llm import KaggleFirstChat, _unicorn_model, message_usage
    from app.agentic_demo.obs import remote_run
    from app.agentic_demo.tracing import Trace, TraceStore

    from .local_audit import CTX
    from .local_v55_rag import TRACE_DIR, write_usage

    # Chỉ dựng DAHL khi Unicorn không dùng được; thiếu khóa DAHL không chặn Unicorn.
    fallback = RunnableLambda(lambda messages, config: _model().invoke(messages, config=config))
    model = KaggleFirstChat(lambda *endpoint: _unicorn_model(*endpoint).bind(max_tokens=4600), fallback)

    def call(messages):
        trace = Trace(TraceStore(TRACE_DIR), 'forms-model')
        trace.row['variant'] = 'v55'
        role = CTX.get().get('actor', '').split('-', 1)[0]
        remote, callbacks = remote_run(trace.id, 'forms-model', trace.id, role, variant='v55')

        def invoke(_):
            response = model.invoke(messages, config={'callbacks': callbacks})
            return response, {'llm_route': response.response_metadata.get('llm_route'),
                              'model_name': response.response_metadata.get('model_name'),
                              'usage': message_usage(response)}

        status = 'error'
        try:
            response = trace.wrap('model', invoke)({})
            status = 'ok'
            return response
        finally:
            trace.finish(status, remote)
            write_usage(trace.row, 'FORMS')

    return RunnableLambda(call)


@cache
def v55_forms():
    from app.agentic_demo.forms.workflow import Forms

    return Forms(Path(__file__).resolve().parents[3] / 'data/forms/v55', forms_model, remote=True, variant='v55')


def register(app, actor, accounts):
    from app.agentic_demo import forms
    from app.agentic_demo.api import lawyer
    from app.agentic_demo.asr_trace import record_transcript, role_for_trace
    from app.agentic_demo.forms import api as form_api
    from app.agentic_demo.ingest import EmptyInputError
    from app.agentic_demo.media import FILE_LIMIT, MediaTypeError, document_type
    from app.agentic_demo.tracing import TraceStore
    from app.agentic_demo.upload_request import read_upload

    from .local_model_catalog import ModelId
    from .local_research import project_result
    from .local_v55_rag import TRACE_DIR, ask_file

    def principal(*roles):
        def dependency(request: Request):
            account = actor(request, set(roles))
            return {'username': account, 'role': accounts[account][0]}
        return dependency

    app.dependency_overrides[form_api.admin] = principal('admin')
    app.dependency_overrides[form_api.reader] = principal('admin', 'lawyer')
    app.dependency_overrides[lawyer] = principal('lawyer')
    app.dependency_overrides[form_api.get_forms] = v55_forms
    app.include_router(form_api.router)

    forms_html = Path(forms.__file__).resolve().parents[1] / 'static/forms.html'

    @app.get('/forms', response_class=HTMLResponse, include_in_schema=False)
    def forms_page(account: str):
        # Shell contains no account data. APIs below it enforce the role independently.
        role = accounts.get(account, (None,))[0]
        if role not in {'admin', 'lawyer'}:
            raise HTTPException(403, 'Biểu mẫu dành cho Quản lý và luật sư.')
        html = forms_html.read_text(encoding='utf-8')
        html = html.replace("const base = '/api/demo/forms';",
                            f"const base = '/api/demo/forms';\nconst v55Account = {json.dumps(account)};")
        html = html.replace("{'X-Demo-Role': role}", "{'X-LawVN-Demo-Account': v55Account}")
        html = html.replace("run(async () => { await list('admin'); notify(''); }, 'Đang tải thư viện…');",
                            f"$('tab-{role}').click();")
        html = html.replace('</main>', '<style>[role=tablist]{display:none}</style></main>')
        return HTMLResponse(html, headers={'X-Frame-Options': 'SAMEORIGIN'})

    @app.post('/api/assistant/research/file')
    async def research_file(request: Request):
        account = actor(request, {'customer', 'admin', 'lawyer'})
        data, claimed, _, question, model = await read_upload(request, FILE_LIMIT, include_question=True,
                                                               include_model=True)
        try:
            model_id = ModelId(model) if model is not None else None
        except ValueError:
            raise HTTPException(422, 'Model không hợp lệ.') from None
        try:
            _, mime = await run_in_threadpool(document_type, data, claimed)
            result = await run_in_threadpool(ask_file, data, mime, account, question, model_id=model_id)
            status, answer, citations = project_result(result)
            return {'status': status, 'answer': answer, 'citations': citations,
                    'source': 'file', 'language': result['language'], 'trace_id': result['trace_id'],
                    'model': result['model']}
        except MediaTypeError:
            raise HTTPException(415, 'Chỉ hỗ trợ PDF, ảnh hoặc DOCX hợp lệ.') from None
        except EmptyInputError:
            raise HTTPException(422, 'Không tìm thấy văn bản trong tệp.') from None
        except Exception:
            raise HTTPException(503, 'Chưa thể đọc tệp hoặc tra cứu kho V7.') from None

    try:
        from lawvn_voice import create_router
    except ModuleNotFoundError as exc:
        if exc.name != 'lawvn_voice':
            raise
        return

    async def voice_principal(connection: HTTPConnection):
        if connection.scope['type'] == 'websocket':
            if (connection.client is None or connection.client.host not in {'127.0.0.1', '::1'}
                    or connection.url.netloc not in {'127.0.0.1:8766', 'localhost:8766'}
                    or connection.headers.get('origin') != f'http://{connection.url.netloc}'):
                raise HTTPException(403, 'Phiên voice chỉ cho phép cùng origin trên máy local.')
            # Browser WS cannot set arbitrary headers. The subprotocol carries
            # the same non-secret demo identity as the existing HTTP header.
            choices = connection.scope.get('subprotocols', [])
            account = choices[0].removeprefix('lawvn-demo.') if len(choices) == 1 and choices[0].startswith('lawvn-demo.') else ''
            if account not in accounts or accounts[account][0] not in {'customer', 'admin', 'lawyer'}:
                raise HTTPException(403, 'Thiếu tài khoản demo.')
            connection.state.voice_subprotocol = choices[0]
        else:
            account = actor(connection, {'customer', 'admin', 'lawyer'})
        token = role_for_trace.set(accounts[account][0])
        try:
            yield
        finally:
            role_for_trace.reset(token)

    store = TraceStore(TRACE_DIR)

    def transcript(kind, text, info):
        from lawvn_voice.engine import DEFAULT_MODEL

        model = Path(os.getenv('LAWVN_VOICE_MODEL') or DEFAULT_MODEL).name
        record_transcript(kind, text, {'model': model, **info, 'llm_route': 'local_asr'},
                          variant='v55', store=store)

    voice = create_router(dependencies=[Depends(voice_principal)], on_transcript=transcript,
                          select_subprotocol=lambda ws: ws.state.voice_subprotocol)
    app.include_router(voice, prefix='/api/voice')
