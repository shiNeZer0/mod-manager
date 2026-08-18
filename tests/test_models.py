from app.models import parse_dependency_key, parse_version_from_name


def test_parse_dependency_key_latest():
    assert parse_dependency_key("AshAuryn.Pose_Tools.latest") == ("AshAuryn", "Pose_Tools", "latest")


def test_parse_dependency_key_versioned():
    assert parse_dependency_key("lv.L-Victoria.3") == ("lv", "L-Victoria", "3")


def test_parse_dependency_key_empty():
    assert parse_dependency_key("") == ("", "", "")


def test_parse_version_from_name():
    assert parse_version_from_name("xiaotumo.CaoYing.2") == "2"
    assert parse_version_from_name("no_version") == ""