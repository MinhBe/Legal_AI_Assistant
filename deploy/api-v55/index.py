"""Entrypoint ASGI ở root của cây staging V5.5; không khởi động backend local."""
import sys
from pathlib import Path

# ONNX Runtime CPU Linux được stage cùng model, không tải khi Function khởi động.
sys.path.insert(0, str(Path(__file__).resolve().parent / 'cloud_vendor'))
from app.v55_cloud import app

__all__ = ['app']
