from __future__ import annotations

import json
from pathlib import Path
import zipfile

import pytest

from appmap.provenance import (
    REDACTED, atomic_json, find_secret, run_lock, run_metadata, validate_resume,
)
from appmap.settings import Settings, redacted_env

PASSWORD = "s3cret pw&1"
ENV = {
    "T2_APP_URL": "http://127.0.0.1:5050/",
    "T2_USERNAME": "user",
    "T2_PASSWORD": PASSWORD,
    "T2_RUN_DIR": "runs/x",
}


def _meta(**overrides: object) -> dict[str, object]:
    args: dict[str, object] = dict(
        app_url="http://127.0.0.1:5050", username="user", seed=7, app_snapshot="snap",
        kit_version="1.0", browser_version="chromium-1", secrets=[PASSWORD], argv=["appmap"],
    )
    args.update(overrides)
    return run_metadata(**args)  # type: ignore[arg-type]


def test_settings_reads_only_t2_vars() -> None:
    settings = Settings.from_env(ENV)
    assert settings.app_url == "http://127.0.0.1:5050"
    assert PASSWORD not in repr(settings)


def test_settings_reports_missing() -> None:
    with pytest.raises(ValueError, match="T2_PASSWORD"):
        Settings.from_env({k: v for k, v in ENV.items() if k != "T2_PASSWORD"})


@pytest.mark.parametrize("name", ["T2_PASSWORD", "DB_PASS", "MY_PWD", "API_KEY", "AUTH_HEADER"])
def test_redacted_env_drops_secrets(name: str) -> None:
    assert name not in redacted_env({name: "x", "T2_USERNAME": "user"})
    assert redacted_env({"T2_USERNAME": "user"})["T2_USERNAME"] == "user"


def test_atomic_json_round_trip(tmp_path: Path) -> None:
    atomic_json(tmp_path / "a.json", {"x": 1})
    assert json.loads((tmp_path / "a.json").read_text(encoding="utf-8")) == {"x": 1}
    assert not (tmp_path / "a.json.tmp").exists()


def test_metadata_has_required_provenance() -> None:
    meta = _meta()
    for key in ("seed", "app_snapshot", "kit_version", "command_line", "source_sha256",
                "browser_version", "username"):
        assert meta[key]


def test_password_typed_on_command_line_is_redacted() -> None:
    meta = _meta(argv=["appmap", "--password", PASSWORD, f"--pw={PASSWORD}"])
    assert PASSWORD not in json.dumps(meta)
    assert meta["command_line"] == ["appmap", "--password", REDACTED, REDACTED]


@pytest.mark.parametrize("field", ["app_snapshot", "kit_version", "browser_version"])
def test_metadata_requires_reportable_fields(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        _meta(**{field: ""})


def test_resume_accepts_identical_and_rejects_changes() -> None:
    meta = _meta()
    validate_resume(meta, dict(meta))
    with pytest.raises(ValueError, match="seed"):
        validate_resume(meta, {**meta, "seed": 2})
    with pytest.raises(ValueError, match="kit_version"):
        validate_resume(meta, {k: v for k, v in meta.items() if k != "kit_version"})


def test_run_lock_is_exclusive(tmp_path: Path) -> None:
    with run_lock(tmp_path / "run"):
        with pytest.raises(OSError):
            with run_lock(tmp_path / "run"):
                pass
    with run_lock(tmp_path / "run"):  # released after exit
        pass


def test_find_secret(tmp_path: Path) -> None:
    (tmp_path / "clean.json").write_text("{}", encoding="utf-8")
    (tmp_path / "trace").mkdir()
    (tmp_path / "trace" / "leak.har").write_text(f"password={PASSWORD}", encoding="utf-8")
    assert find_secret(tmp_path, PASSWORD) == [tmp_path / "trace" / "leak.har"]


def test_find_secret_url_encoded_and_zipped(tmp_path: Path) -> None:
    (tmp_path / "form.har").write_text("password=s3cret+pw%261", encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "recording.bin", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("network.json", f"typed: {PASSWORD}" * 50)
    assert find_secret(tmp_path, PASSWORD) == [tmp_path / "form.har", tmp_path / "recording.bin"]


def test_find_secret_json_escaped_nested_zip_and_corrupt(tmp_path: Path) -> None:
    secret = 'q"uo\\te'
    (tmp_path / "a.json").write_text(json.dumps({"typed": secret}), encoding="utf-8")
    inner = tmp_path / "inner.zip"
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("x.txt", secret)
    with zipfile.ZipFile(tmp_path / "b.zip", "w") as z:
        z.write(inner, "inner.zip")
    inner.unlink()
    (tmp_path / "c.zip").write_bytes(b"PK\x03\x04 not really a zip")
    with zipfile.ZipFile(tmp_path / "clean.zip", "w") as z:
        z.writestr("ok.txt", "nothing here")
    assert find_secret(tmp_path, secret) == [tmp_path / "a.json", tmp_path / "b.zip",
                                             tmp_path / "c.zip"]
