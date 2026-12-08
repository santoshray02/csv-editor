"""Security regression tests: path sandboxing, SSRF, formula sandboxing, no pickle."""

import os
import pickle
import socket

import httpx
import pandas as pd
import pytest

from csv_editor.models.csv_session import CSVSession
from csv_editor.models.history_manager import HistoryManager, HistoryStorage
from csv_editor.tools import io_operations
from csv_editor.tools.auto_save_operations import configure_auto_save
from csv_editor.tools.history_operations import export_history
from csv_editor.tools.io_operations import export_csv, load_csv, load_csv_from_content
from csv_editor.tools.transformations import add_column
from csv_editor.utils.formula import FormulaError, validate_formula
from csv_editor.utils.security import AccessDeniedError, check_url_allowed, resolve_allowed_path

CSV = "a,b\n1,2\n3,4\n"


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    monkeypatch.setenv("CSV_EDITOR_ALLOWED_DIRS", str(allowed))
    return allowed, outside


async def _session() -> str:
    return (await load_csv_from_content(content=CSV))["session_id"]


# ---------------------------------------------------------------- paths


def test_resolve_allowed_path(sandbox):
    allowed, outside = sandbox
    assert resolve_allowed_path(allowed / "x.csv") == (allowed / "x.csv").resolve()
    for bad in (outside / "x.csv", allowed / ".." / "outside" / "x.csv", "/etc/passwd", ""):
        with pytest.raises(AccessDeniedError):
            resolve_allowed_path(bad)


def test_multiple_allowed_dirs(sandbox, monkeypatch):
    allowed, outside = sandbox
    monkeypatch.setenv("CSV_EDITOR_ALLOWED_DIRS", os.pathsep.join([str(allowed), str(outside)]))
    resolve_allowed_path(outside / "x.csv")


def test_default_allowed_dir_is_cwd(tmp_path, monkeypatch):
    monkeypatch.delenv("CSV_EDITOR_ALLOWED_DIRS", raising=False)
    monkeypatch.chdir(tmp_path)
    resolve_allowed_path("x.csv")
    with pytest.raises(AccessDeniedError):
        resolve_allowed_path(tmp_path.parent / "x.csv")


@pytest.mark.skipif(os.name == "nt", reason="symlinks need admin rights on Windows")
def test_symlink_escape_blocked(sandbox):
    allowed, outside = sandbox
    (allowed / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(AccessDeniedError):
        resolve_allowed_path(allowed / "link" / "x.csv")


async def test_load_csv_outside_sandbox_rejected(sandbox):
    _, outside = sandbox
    target = outside / "secret.csv"
    target.write_text(CSV)
    result = await load_csv(file_path=str(target))
    assert result["success"] is False
    assert "outside the allowed" in result["error"]


async def test_export_outside_sandbox_rejected(sandbox):
    allowed, outside = sandbox
    sid = await _session()
    bad = await export_csv(session_id=sid, file_path=str(outside / "pwn.csv"))
    assert bad["success"] is False
    assert not (outside / "pwn.csv").exists()

    good = await export_csv(session_id=sid, file_path=str(allowed / "ok.csv"))
    assert good["success"] is True
    assert (allowed / "ok.csv").exists()


async def test_export_history_outside_sandbox_rejected(sandbox):
    _, outside = sandbox
    sid = await _session()
    result = await export_history(session_id=sid, file_path=str(outside / "h.json"))
    assert result["success"] is False
    assert not (outside / "h.json").exists()


async def test_configure_auto_save_outside_sandbox_rejected(sandbox):
    _, outside = sandbox
    sid = await _session()
    for kwargs in (
        {"strategy": "custom", "custom_path": str(outside / "x.csv")},
        {"strategy": "backup", "backup_dir": str(outside / "backups")},
    ):
        result = await configure_auto_save(session_id=sid, **kwargs)
        assert result["success"] is False, kwargs
    assert not (outside / "backups").exists()


async def test_auto_save_write_is_checked_at_save_time(sandbox):
    _, outside = sandbox
    session = CSVSession()
    session.load_data(pd.DataFrame({"a": [1]}))
    result = await session._save_callback(
        str(outside / "x.csv"), session.auto_save_config.format, "utf-8"
    )
    assert result["success"] is False
    assert not (outside / "x.csv").exists()


def test_url_source_never_becomes_overwrite_target():
    session = CSVSession()
    session.load_data(pd.DataFrame({"a": [1]}), "https://example.com/data.csv")
    assert session.auto_save_manager.original_file_path is None


# ---------------------------------------------------------------- SSRF


@pytest.fixture
def fake_dns(monkeypatch):
    table = {"public.test": "93.184.216.34", "internal.test": "10.0.0.5"}

    def getaddrinfo(host, *args, **kwargs):
        ip = table.get(host) or host
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, 0))]

    monkeypatch.setattr("csv_editor.utils.security.socket.getaddrinfo", getaddrinfo)
    monkeypatch.delenv("CSV_EDITOR_ALLOW_PRIVATE_URLS", raising=False)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/x.csv",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.1.2.3/x.csv",
        "http://192.168.0.1/x.csv",
        "http://[::1]/x.csv",
        "http://[::ffff:127.0.0.1]/x.csv",
        "http://0.0.0.0/x.csv",
        "http://internal.test/x.csv",
    ],
)
def test_private_urls_blocked(fake_dns, url):
    with pytest.raises(AccessDeniedError):
        check_url_allowed(url)


def test_public_url_allowed(fake_dns):
    check_url_allowed("https://public.test/x.csv")


def test_private_urls_opt_in(fake_dns, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_ALLOW_PRIVATE_URLS", "true")
    check_url_allowed("http://127.0.0.1/x.csv")


def _mock_client(monkeypatch, handler):
    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        return real(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(io_operations.httpx, "AsyncClient", factory)


async def test_redirect_to_internal_host_blocked(fake_dns, monkeypatch):
    def handler(request):
        if request.url.host == "public.test":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/creds"})
        raise AssertionError(f"internal host was contacted: {request.url}")

    _mock_client(monkeypatch, handler)
    result = await io_operations.load_csv_from_url(url="http://public.test/x.csv")
    assert result["success"] is False
    assert "Redirect blocked" in result["error"]


async def test_url_load_happy_path(fake_dns, monkeypatch):
    _mock_client(monkeypatch, lambda request: httpx.Response(200, text=CSV))
    result = await io_operations.load_csv_from_url(url="http://public.test/x.csv")
    assert result["success"] is True
    assert result["rows_affected"] == 2


# ---------------------------------------------------------------- formulas


@pytest.mark.parametrize(
    "formula", ["a + b", "a * 2 - b / 3", "sqrt(a) + abs(b)", "(a > 1) & (b < 4)", "`a` ** 2"]
)
def test_safe_formulas_accepted(formula):
    validate_formula(formula, ["a", "b"])


@pytest.mark.parametrize(
    "formula",
    [
        "a.__class__",
        "a.values",
        "a[0]",
        "@os",
        "__import__('os')",
        "a.sum()",
        "c = a + b",
        "lambda: 1",
        "nope + 1",
        "[a, b]",
        "x" * 2000,
    ],
)
def test_unsafe_formulas_rejected(formula):
    with pytest.raises(FormulaError):
        validate_formula(formula, ["a", "b"])


async def test_add_column_rejects_unsafe_formula():
    sid = await _session()
    bad = await add_column(session_id=sid, name="c", formula="a.__class__")
    assert bad["success"] is False
    good = await add_column(session_id=sid, name="c", formula="a + b")
    assert good["success"] is True


# ---------------------------------------------------------------- history persistence (no pickle)


class _Boom:
    def __reduce__(self):
        return (pytest.fail, ("legacy pickle file was unpickled!",))


def test_legacy_pickle_history_is_never_loaded(tmp_path):
    session_id = "s1"
    (tmp_path / f"history_{session_id}.pkl").write_bytes(pickle.dumps(_Boom()))
    snap_dir = tmp_path / "snapshots" / session_id
    snap_dir.mkdir(parents=True)
    (snap_dir / "snapshot_op1.pkl").write_bytes(pickle.dumps(_Boom()))

    for storage in (HistoryStorage.JSON, HistoryStorage.PICKLE):
        manager = HistoryManager(session_id, storage_type=storage, history_dir=str(tmp_path))
        assert manager.storage_type == HistoryStorage.JSON
        assert manager.history == []


def test_history_snapshots_round_trip_as_parquet(tmp_path):
    df = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    manager = HistoryManager("s2", storage_type=HistoryStorage.JSON, history_dir=str(tmp_path))
    manager.add_operation("load", {"shape": df.shape}, current_data=df)

    files = list((tmp_path / "snapshots" / "s2").iterdir())
    assert [f.suffix for f in files] == [".parquet"]

    reloaded = HistoryManager("s2", storage_type=HistoryStorage.JSON, history_dir=str(tmp_path))
    assert len(reloaded.history) == 1
    pd.testing.assert_frame_equal(reloaded.history[0].data_snapshot, df)


# ---------------------------------------------------------------- configurable locations


def test_all_default_locations_come_from_settings(tmp_path, monkeypatch):
    from csv_editor.models.auto_save import AutoSaveConfig, AutoSaveManager, AutoSaveStrategy

    monkeypatch.setenv("CSV_EDITOR_CSV_HISTORY_DIR", str(tmp_path / "hist"))
    monkeypatch.setenv("CSV_EDITOR_BACKUP_DIR", str(tmp_path / "bak"))

    assert HistoryManager("s3").history_dir == str(tmp_path / "hist")
    config = AutoSaveConfig(strategy=AutoSaveStrategy.OVERWRITE)
    assert config.backup_dir == str(tmp_path / "bak")
    # with no original file, overwrite falls back into the backup dir, not the cwd
    assert AutoSaveManager("s3", config)._get_save_path().startswith(str(tmp_path / "bak"))


async def test_default_export_location_is_configurable(tmp_path, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_EXPORT_DIR", str(tmp_path / "exports"))
    sid = await _session()
    result = await export_csv(session_id=sid)
    assert result["success"] is True
    assert result["data"]["file_path"].startswith(str(tmp_path / "exports"))
