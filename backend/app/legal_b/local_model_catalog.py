"""Danh mục và trạng thái tuyến chat V5.5; không trả thông tin xác thực."""
import os
from datetime import datetime
from enum import StrEnum
from urllib.parse import urlsplit

DAHL_BASE = 'https://inference.dahl.global/v1'
UNICORN_WIRE = 'unicorn-r3'
UNICORN_PROFILE = 'Fine-tune Unicorn'  # Chuỗi đã lưu trong workforce/management.


class ModelId(StrEnum):
    UNICORN = 'unicorn'
    GLM = 'glm'
    MINIMAX = 'minimax'
    DEEPSEEK = 'deepseek'


DAHL_MODELS = {
    ModelId.GLM: 'zai-org/GLM-5.3-Flash',
    ModelId.MINIMAX: 'MiniMaxAI/MiniMax-M2.7',
    ModelId.DEEPSEEK: 'deepseek-ai/DeepSeek-V4-Flash-0731',
}


def dahl_route():
    from app.agentic_demo import llm

    config = llm._provider_settings()
    route = config.cloud_route()
    # Không chấp nhận host thay thế, base URL tùy biến hay key DeepSeek legacy.
    if (route is None or route.base_url.rstrip('/') != DAHL_BASE
            or getattr(route, 'source', None) == 'DEEPSEEK_API_KEY'):
        return config, None
    return config, route


def _expiry_hint():
    value = os.getenv('DEMO_PRIMARY_LLM_EXPIRES_AT', '')
    try:
        return datetime.fromisoformat(value).isoformat() if len(value) <= 35 else None
    except ValueError:
        return None


def model_rows():
    from app.agentic_demo import llm_routing

    endpoint = llm_routing.primary_endpoint()
    coordinates = endpoint[:2] if endpoint else llm_routing.primary_coordinates()
    online = bool(endpoint and llm_routing.primary_healthy(endpoint[0]))
    unicorn = {'id': ModelId.UNICORN, 'label': 'Unicorn-R3 8B (Kaggle, fine-tune)',
               'provider': 'Kaggle', 'wire_model': coordinates[1] if coordinates else UNICORN_WIRE,
               'status': 'online' if online else 'offline', 'default': online,
               'note': 'Khi Unicorn không khả dụng, dùng GLM qua DAHL.',
               'endpoint_host': urlsplit(coordinates[0]).hostname if coordinates else None}
    if expiry := _expiry_hint():
        unicorn['expires_hint'] = expiry
    _, route = dahl_route()
    return [unicorn, *(
        {'id': model_id, 'label': wire, 'provider': 'DAHL', 'wire_model': wire,
         'status': 'configured' if route else 'offline',
         'default': model_id == ModelId.GLM and not online,
         'note': 'Qua gateway DAHL; không gọi thử khi tải danh mục.'}
        for model_id, wire in DAHL_MODELS.items()
    )]
