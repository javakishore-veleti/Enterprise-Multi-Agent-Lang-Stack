"""System settings DAO: json and db modes, cache behaviour, factory singleton, AppReqCtx required (offline)."""

import json
import sqlite3

import pytest

from common.dtos.app_dtos import AppReq, AppReqCtx
from core.dao.objects_factory import ObjectsFactory, get_dao
from core.dao.system.system_settings_dao import SystemSettingsDao
from core.dao.system.system_settings_dao_impl import SystemSettingsDaoImpl, load_system_settings_cache


@pytest.fixture(autouse=True)
def fresh_singleton():
    SystemSettingsDaoImpl.reset_for_tests()
    yield
    SystemSettingsDaoImpl.reset_for_tests()


def ctx(**data) -> AppReqCtx:
    return AppReqCtx(req=AppReq(ctxData=data))


def make_json_dao(tmp_path):
    path = tmp_path / "system_settings.json"
    return SystemSettingsDaoImpl(store="json", json_path=path, db_path=tmp_path / "unused.db"), path


def test_json_round_trip_persists_across_instances(tmp_path):
    dao, path = make_json_dao(tmp_path)
    dao.set_setting(ctx(key="ollama_deployment", value="each_node"))
    assert json.loads(path.read_text(encoding="utf-8")) == {"ollama_deployment": "each_node"}

    SystemSettingsDaoImpl.reset_for_tests()
    fresh = SystemSettingsDaoImpl(store="json", json_path=path, db_path=tmp_path / "unused.db")
    assert fresh.get_setting(ctx(key="ollama_deployment")) == "each_node"


def test_missing_file_reads_as_empty_and_is_created_on_first_write(tmp_path):
    dao, path = make_json_dao(tmp_path)
    assert dao.get_settings(ctx()) == {}
    assert not path.exists()
    dao.set_setting(ctx(key="a", value=1))
    assert path.exists()


def test_reads_are_served_from_cache_not_the_file(tmp_path):
    dao, path = make_json_dao(tmp_path)
    dao.set_setting(ctx(key="k", value="v1"))
    path.write_text(json.dumps({"k": "changed on disk"}), encoding="utf-8")
    assert dao.get_setting(ctx(key="k")) == "v1"
    assert dao.refresh_cache(ctx())["k"] == "changed on disk"
    assert dao.get_setting(ctx(key="k")) == "changed on disk"


def test_set_updates_cache_and_file(tmp_path):
    dao, path = make_json_dao(tmp_path)
    dao.load_all(ctx())
    dao.set_setting(ctx(key="x", value={"nested": [1, 2]}))
    assert dao.get_setting(ctx(key="x")) == {"nested": [1, 2]}
    assert json.loads(path.read_text(encoding="utf-8"))["x"] == {"nested": [1, 2]}


def test_failed_write_rolls_back_cache(tmp_path, monkeypatch):
    dao, _ = make_json_dao(tmp_path)
    dao.set_setting(ctx(key="keep", value="old"))

    def boom(data):
        raise OSError("disk full")

    monkeypatch.setattr(dao, "_write_json", boom)
    with pytest.raises(OSError):
        dao.set_setting(ctx(key="keep", value="new"))
    assert dao.get_setting(ctx(key="keep")) == "old"


def test_db_mode_round_trip(tmp_path):
    db = tmp_path / "settings.db"
    dao = SystemSettingsDaoImpl(store="db", json_path=tmp_path / "unused.json", db_path=db)
    dao.set_setting(ctx(key="ollama_deployment", value="dedicated_server"))
    dao.set_setting(ctx(key="ollama_deployment", value="local"))

    rows = sqlite3.connect(db).execute("SELECT key, value FROM system_settings").fetchall()
    assert rows == [("ollama_deployment", '"local"')]

    SystemSettingsDaoImpl.reset_for_tests()
    fresh = SystemSettingsDaoImpl(store="db", json_path=tmp_path / "unused.json", db_path=db)
    assert fresh.load_all(ctx()) == {"ollama_deployment": "local"}


def test_invalid_store_mode_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        SystemSettingsDaoImpl(store="yaml", json_path=tmp_path / "a.json", db_path=tmp_path / "a.db")


def test_set_requires_key_and_value(tmp_path):
    dao, _ = make_json_dao(tmp_path)
    with pytest.raises(ValueError):
        dao.set_setting(ctx(value=1))
    with pytest.raises(ValueError):
        dao.set_setting(ctx(key="k"))


def test_non_json_value_is_rejected_before_cache_change(tmp_path):
    dao, _ = make_json_dao(tmp_path)
    with pytest.raises(TypeError):
        dao.set_setting(ctx(key="k", value=object()))
    assert dao.get_setting(ctx(key="k")) is None


def test_factory_returns_the_same_singleton_twice():
    first = ObjectsFactory().get(SystemSettingsDao)
    second = get_dao(SystemSettingsDao)
    assert first is second
    assert isinstance(first, SystemSettingsDaoImpl)
    assert ObjectsFactory() is ObjectsFactory()


def test_factory_unknown_interface_raises():
    class Unknown:
        pass

    with pytest.raises(KeyError):
        ObjectsFactory().get(Unknown)


def test_every_dao_method_requires_an_app_req_ctx(tmp_path):
    dao, _ = make_json_dao(tmp_path)
    for name in ("load_all", "refresh_cache", "get_settings", "get_setting", "set_setting"):
        with pytest.raises(TypeError):
            getattr(dao, name)({"key": "k"})
        with pytest.raises(TypeError):
            getattr(dao, name)()


def test_startup_loader_fills_cache(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"startup": True}), encoding="utf-8")
    dao = SystemSettingsDaoImpl(store="json", json_path=path, db_path=tmp_path / "x.db")
    ObjectsFactory()._singletons[SystemSettingsDao] = dao
    try:
        assert load_system_settings_cache() == {"startup": True}
        assert dao.get_setting(ctx(key="startup")) is True
    finally:
        ObjectsFactory()._singletons.pop(SystemSettingsDao, None)
