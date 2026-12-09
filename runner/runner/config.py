"""Runner configuration sourced from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default



def _sdk_root() -> Path:
    """ANDROID_SDK_ROOT / ANDROID_HOME, else the usual install locations."""
    for env in ("ANDROID_SDK_ROOT", "ANDROID_HOME"):
        if os.environ.get(env):
            return Path(os.environ[env])
    for cand in (
        "~/Library/Android/sdk",
        "/opt/homebrew/share/android-commandlinetools",
        "/usr/local/share/android-commandlinetools",
        "~/Android/Sdk",
    ):
        p = Path(cand).expanduser()
        if (p / "emulator").is_dir() or (p / "platform-tools").is_dir():
            return p
    return Path("/opt/android-sdk")

@dataclass(frozen=True)
class RunnerConfig:
    redis_url: str = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    grading_queue: str = os.environ.get("GRADING_QUEUE", "masdojo:grading")
    database_url: str = os.environ.get(
        "DATABASE_URL", "postgresql+psycopg://masdojo:masdojo@localhost:5432/masdojo"
    )

    tasks_root: Path = Path(os.environ.get("TASKS_ROOT", "/app/tasks"))
    # Writable store for instructor-authored / APK-overridden tasks (read-only
    # mount on the runner). A file here wins over the tasks_root package.
    task_store_root: Path = Path(os.environ.get("TASK_STORE_ROOT", "/app/task-store"))
    artifacts_dir: Path = Path(os.environ.get("ARTIFACTS_DIR", "/app/artifacts"))

    job_timeout_sec: int = _int("GRADING_JOB_TIMEOUT_SEC", 420)

    avd_name: str = os.environ.get("AVD_NAME", "masdojo_avd")
    android_sdk_root: Path = field(default_factory=lambda: _sdk_root())
    frida_version: str = os.environ.get("FRIDA_VERSION", "16.7.19")
    mitm_port: int = _int("MITM_PORT", 8081)
    emulator_serial: str = os.environ.get("EMULATOR_SERIAL", "emulator-5554")

    @property
    def emulator_serials(self) -> list[str]:
        """Every emulator this agent serves (EMULATOR_SERIALS=a,b), else the one."""
        raw = os.environ.get("EMULATOR_SERIALS", "")
        listed = [x.strip() for x in raw.split(",") if x.strip()]
        return listed or ([self.emulator_serial] if self.emulator_serial else [])

    # When true, the runner does not drive a real emulator. Used for unit tests
    # and for environments without KVM; graders that don't need a live device
    # (flag/static_assert) still grade correctly.
    dry_run: bool = os.environ.get("RUNNER_DRY_RUN", "false").lower() in {"1", "true", "yes"}

    # When true, the runner ATTACHES to an already-running AVD (provisioned by
    # `make avd-up` on the participant's host) instead of booting + snapshotting
    # its own. This is the local single-participant model: the emulator is owned
    # by the participant, the runner just grades against it.
    attach_mode: bool = os.environ.get("RUNNER_ATTACH", "false").lower() in {"1", "true", "yes"}


config = RunnerConfig()
