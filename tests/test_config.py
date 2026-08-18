from app import config


def test_config_load_save(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    cfg = config.Config().load()
    assert cfg.source_dir == config.DEFAULT_SOURCE_DIR

    cfg.source_dir = r"D:\some\dir"
    cfg.save()
    cfg2 = config.Config().load()
    assert cfg2.source_dir == r"D:\some\dir"


def test_dirs_getters(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert config.get_cache_dir().exists()
    assert config.get_preview_cache_dir().exists()