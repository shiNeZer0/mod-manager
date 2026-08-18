"""全局测试隔离：将 LOCALAPPDATA 指向临时目录，防止测试写入真实用户配置/缓存。"""
import pytest


@pytest.fixture(autouse=True)
def _isolate_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    yield