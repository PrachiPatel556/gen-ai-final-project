"""The agent's only inputs: four T2_* environment variables (brief section 5).

Credentials come only from the environment. The CLI must never accept a password
as an argument, so it can't reach shell history or metadata.json.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import os
from pathlib import Path

REQUIRED = ("T2_APP_URL", "T2_USERNAME", "T2_PASSWORD", "T2_RUN_DIR")
SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASS", "PWD", "CREDENTIAL", "AUTH", "COOKIE")


@dataclass(frozen=True)
class Settings:
    app_url: str
    username: str
    password: str = field(repr=False)
    run_dir: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        source = os.environ if env is None else env
        missing = [name for name in REQUIRED if not source.get(name)]
        if missing:
            raise ValueError("Missing required environment variables: " + ", ".join(missing))
        return cls(
            app_url=source["T2_APP_URL"].rstrip("/"),
            username=source["T2_USERNAME"],
            password=source["T2_PASSWORD"],
            run_dir=Path(source["T2_RUN_DIR"]),
        )


def redacted_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environment for the `t2` subprocess, with secret-looking names removed.

    Never write this to a run record: it still holds unrelated machine settings.
    """
    source = os.environ if env is None else env
    return {k: v for k, v in source.items() if not any(m in k.upper() for m in SECRET_MARKERS)}
