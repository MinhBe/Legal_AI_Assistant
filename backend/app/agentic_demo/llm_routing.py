"""Kaggle endpoint selection: read generated coordinates, never read a key file."""
import asyncio
import hashlib
import os
import re
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

import httpx
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langchain_core.runnables.config import merge_configs
from openai import APIConnectionError, APIStatusError, APITimeoutError

from app.llm.router import strip_think

from .tracing import record_llm_route

ENDPOINT_FILE = Path(__file__).resolve().parents[3] / 'data/demo/kaggle/endpoint.env'
_TUNNEL = re.compile(r'https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.trycloudflare\.com/v1')
_health_lock = Lock()
_health_entry = None


def safe_base_url(value, *, require_v1=False):
    if '\\' in value or any(char.isspace() for char in value):
        raise ValueError('Endpoint không hợp lệ.')
    url = urlsplit(value)
    try:
        host = httpx.URL(value).raw_host.decode('ascii').rstrip('.').lower()
    except httpx.InvalidURL as exc:
        raise ValueError('Endpoint không hợp lệ.') from exc
    if host == 'deepseek.com' or host.endswith('.deepseek.com'):
        raise ValueError('Demo không gọi DeepSeek trực tiếp.')
    if (not host or '%' in host or url.username is not None or url.query or url.fragment
            or not (url.scheme == 'https' or (url.scheme == 'http' and host in {'127.0.0.1', 'localhost', '::1'}))
            or (require_v1 and url.path.rstrip('/') != '/v1')):
        raise ValueError('Endpoint phải là HTTPS (HTTP chỉ dùng cho localhost), không có userinfo/query/fragment.')
    return value.rstrip('/')


def primary_coordinates():
    values = {}
    explicit = os.getenv('DEMO_PRIMARY_LLM_URL', '').strip().rstrip('/')
    if not explicit:
        try:
            for line in ENDPOINT_FILE.read_text(encoding='ascii').splitlines():
                name, _, value = line.partition('=')
                if name in {'DEMO_PRIMARY_LLM_URL', 'DEMO_PRIMARY_LLM_MODEL'}:
                    values[name] = value.strip()
        except (OSError, UnicodeError):
            return None
        if not _TUNNEL.fullmatch(values.get('DEMO_PRIMARY_LLM_URL', '')):
            return None
    url = explicit or values['DEMO_PRIMARY_LLM_URL']
    try:
        if not urlsplit(url).path:
            url += '/v1'
        url = safe_base_url(url, require_v1=True)
    except ValueError:
        return None
    model = (os.getenv('DEMO_PRIMARY_LLM_MODEL') or values.get('DEMO_PRIMARY_LLM_MODEL') or 'unicorn-r3').strip()
    return (url, model) if model else None


def primary_endpoint():
    coordinates = primary_coordinates()
    key = os.getenv(os.getenv('DEMO_PRIMARY_LLM_KEY_ENV') or 'LAWVN_UNICORN_KEY', '').strip()
    return (*coordinates, key) if coordinates and key else None


def primary_healthy(base_url):
    key = os.getenv(os.getenv('DEMO_PRIMARY_LLM_KEY_ENV') or 'LAWVN_UNICORN_KEY', '').strip()
    identity = (base_url, hashlib.sha256(key.encode()).digest())
    headers = {'Authorization': f'Bearer {key}'} if key else {}
    global _health_entry
    with _health_lock:
        if _health_entry and _health_entry[0] == identity and monotonic() < _health_entry[1]:
            return _health_entry[2]
        try:
            response = httpx.get(base_url.removesuffix('/v1') + '/health', headers=headers,
                                 timeout=3, follow_redirects=False, trust_env=False)
            data = response.json() if response.status_code == 200 else None
            # New gateway may be degraded for media while LLM is ready; retain legacy health support.
            ok = isinstance(data, dict) and data.get('llm', data.get('status')) == 'ok'
        except (httpx.HTTPError, ValueError, UnicodeError):
            ok = False
        _health_entry = (identity, monotonic() + 30, ok)
        return ok


class KaggleFirstChat(RunnableLambda):
    """Đặt Unicorn trước chuỗi DAHL → Space, không thay đổi failover của H1."""

    def __init__(self, factory, fallback, binding=None):
        self.factory, self.fallback, self.binding = factory, fallback, binding
        super().__init__(self._call, afunc=self._acall, name='demo_kaggle_first')

    def bind_tools(self, tools, **kwargs):
        fallback = self.fallback.bind_tools(tools, **kwargs) if self.fallback is not None else None
        return KaggleFirstChat(self.factory, fallback, (tools, kwargs))

    def _primary(self):
        endpoint = primary_endpoint() if self.factory is not None else None
        if not endpoint:
            return None, 'kaggle_unicorn:not_configured' if self.factory is not None else 'fallback_only'
        if not primary_healthy(endpoint[0]):
            return None, 'kaggle_unicorn:unhealthy'
        chat = self.factory(*endpoint)
        if self.binding is not None:
            tools, kwargs = self.binding
            chat = chat.bind_tools(tools, **kwargs)
        return chat, 'primary_healthy'

    @staticmethod
    def _error(exc):
        if isinstance(exc, APITimeoutError):
            return 'kaggle_unicorn:timeout'
        if isinstance(exc, APIStatusError):
            return f'kaggle_unicorn:{exc.status_code}'
        return 'kaggle_unicorn:connection_error'

    @staticmethod
    def _finish(message, reason, route):
        metadata = message.response_metadata
        route = metadata.get('llm_route', route)
        if route == 'hf_space_1p7b' and (fallback := metadata.get('llm_fallback_reason')) not in (None, 'fallback_only'):
            reason += ';dahl:' + fallback.removeprefix('http_')
        metadata.update(llm_route=route, llm_route_reason=reason)
        if isinstance(message.content, str):
            message.content = strip_think(message.content)
        record_llm_route(metadata)
        return message

    def _fallback(self, config, reason):
        if self.fallback is None:
            record_llm_route({'llm_route_reason': reason})
            raise RuntimeError('Không có tuyến LLM demo sẵn sàng; kiểm tra Kaggle, DAHL hoặc Space.')
        return merge_configs(config, {'metadata': {'llm_route_reason': reason}})

    def _call(self, value, config: RunnableConfig):
        primary, reason = self._primary()
        if primary is not None:
            try:
                active = merge_configs(config, {'metadata': {'llm_route_reason': reason}})
                return self._finish(primary.invoke(value, config=active), reason, 'kaggle_unicorn')
            except (APIConnectionError, APIStatusError) as exc:
                reason = self._error(exc)
        active = self._fallback(config, reason)
        return self._finish(self.fallback.invoke(value, config=active), reason, 'dahl')

    async def _acall(self, value, config: RunnableConfig):
        primary, reason = await asyncio.to_thread(self._primary)
        if primary is not None:
            try:
                active = merge_configs(config, {'metadata': {'llm_route_reason': reason}})
                return self._finish(await primary.ainvoke(value, config=active), reason, 'kaggle_unicorn')
            except (APIConnectionError, APIStatusError) as exc:
                reason = self._error(exc)
        active = self._fallback(config, reason)
        return self._finish(await self.fallback.ainvoke(value, config=active), reason, 'dahl')
