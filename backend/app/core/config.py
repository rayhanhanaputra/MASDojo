"""Application configuration, loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings sourced from environment variables.

    Mirrors the keys documented in `.env.example`.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # Security
    jwt_secret: str = "change-me-to-a-long-random-hex-string"
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_min: int = 120
    master_key: str = "change-me-fernet-key"

    # Database
    database_url: str = "postgresql+psycopg://masdojo:masdojo@localhost:5432/masdojo"

    # Redis / queue
    redis_url: str = "redis://localhost:6379/0"
    grading_queue: str = "masdojo:grading"

    # Backend
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173"
    # Also allow the app opened from the local network or a WARP/Tailscale
    # overlay (http://<ip>:5173),
    # so the instance can be hosted on 0.0.0.0 for a room. Empty disables it.
    cors_origin_regex: str = (
        r"^https?://(localhost|127\.0\.0\.1|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}"
        r"|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2}"
        # 100.64.0.0/10: Cloudflare WARP / Tailscale style overlay networks
        r"|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])(\.\d{1,3}){2})(:\d+)?$"
    )

    # Deployment mode
    # SOLO_MODE: run for a single local participant — no login, a single implicit
    # local profile, straight into the curriculum. Keep false for the multi-user
    # hosted deployment.
    solo_mode: bool = False
    # Comma-separated emails that are granted the "admin" role on registration
    # (hosted mode bootstrap). As a fallback, the very first registered user
    # also becomes admin so a fresh self-host always has one. Env: ADMIN_EMAILS.
    admin_emails: str = ""
    # Per-install differentiator mixed into seeded-challenge seeds so each
    # participant's targets differ even in solo mode (a single fixed profile).
    # `make env` generates a random value; empty = no differentiation.
    install_salt: str = ""

    # ── Interactive lab playground ──────────────────────────────────────────
    # Enable the live terminal playground. The emulator-backed path needs a KVM
    # host; without one the terminal still works against the placeholder shell.
    lab_enabled: bool = True
    # Command spawned for a lab terminal. Placeholder default is a shell inside
    # the backend container; on a KVM host set this to attach to the session
    # device, e.g. "adb -s emulator-5554 shell". %(serial)s is substituted with
    # the session's device serial when present.
    # Interactive and themed: same prompt in solo and hosted.
    lab_shell_command: str = "/usr/bin/bash --rcfile /etc/masdojo/bashrc -i"
    # Name of the isolated lab container to exec the terminal into (via the
    # docker socket). When empty or the container isn't running, the terminal
    # falls back to the placeholder shell in SOLO mode only - never in hosted,
    # where that would expose backend secrets. Env: LAB_CONTAINER.
    lab_container: str = ""
    # ── Per-session isolated lab (hosted mode) ──
    # In hosted mode each lab session runs in its own ephemeral, hardened
    # container (built from this image) instead of a shared one, so learners
    # can't see each other's files/processes. Solo mode keeps the shared path.
    lab_image: str = "masdojo-lab"
    # Host path of the repo + the task-store docker volume name, so per-session
    # `docker run` can mount the committed targets (daemon resolves these
    # host-side). Set HOST_REPO_DIR=${PWD} and the volume name in compose.
    host_repo_dir: str = ""
    lab_task_store_volume: str = "masdojo_task-store"
    # Runtime-tuned settings - lab session TTL, per-session resource caps, the
    # visual stream URL, grading job timeout, device pool (image/port/serial/
    # boot timeout), and the mentor rate limit - are admin-configurable on the
    # instance config in the DB, not env (set them from Admin -> Instance
    # settings without a redeploy).

    # Where curriculum task packages live (mounted read-only in compose).
    tasks_dir: Path = Field(default=Path("tasks"))

    # Writable store for instructor-authored / APK-overridden tasks. Mounted
    # read-write in the backend and read-only in the runner. Per task:
    # <task_store_dir>/<task_id>/app/target.apk and /artifacts/*. When a file
    # exists here it takes precedence over the read-only tasks_dir package.
    task_store_dir: Path = Field(default=Path("task-store"))

    # The all-in-one vulnerable target APK, served for download once built via
    # `infra/build-apps.sh vaultbank` (mounted read-only in compose).
    target_apk_path: Path = Field(default=Path("apps/vaultbank/MASDojo.apk"))

    # Escape hatch for local dev only: allow boot with the placeholder secrets.
    allow_insecure_defaults: bool = False

    # ── AI mentor (BYOK) ──
    # Anthropic-compatible endpoint. Point this at a proxy/gateway (e.g. an
    # LLM router) to use a custom base URL; the provider appends `/v1/messages`.
    # Default is the official API. Env: ANTHROPIC_BASE_URL.
    anthropic_base_url: str = "https://api.anthropic.com"
    # Model id sent to the endpoint. Env: ANTHROPIC_MODEL.
    anthropic_model: str = "claude-sonnet-4-6"
    # Optional install-level Anthropic key, used as a fallback only when a user
    # has not set their own key in-app. Handy for SOLO_MODE / workshop demos so
    # the mentor works with zero UI steps. Empty = pure per-user BYOK.
    # Env: ANTHROPIC_API_KEY.
    anthropic_api_key: str = ""

    # OpenAI provider — also usable against any OpenAI-compatible gateway/proxy
    # (the provider appends `/v1/chat/completions`). Env: OPENAI_BASE_URL,
    # OPENAI_MODEL, OPENAI_API_KEY (install-level fallback key).
    openai_base_url: str = "https://api.openai.com"
    openai_model: str = "gpt-4o"
    openai_api_key: str = ""
    # Extra JSON merged into every OpenAI-compatible request body. Default empty
    # so stock OpenAI is untouched. Use it to tame slow "reasoning"/"thinking"
    # models behind a gateway that otherwise spend 60-90s generating hidden
    # reasoning tokens before answering (the mentor appears to hang). For a Qwen
    # "thinking" model on vLLM/SGLang: OPENAI_EXTRA_BODY={"chat_template_kwargs":
    # {"enable_thinking":false}}. For OpenAI o-series: {"reasoning_effort":"low"}.
    openai_extra_body: str = ""

    @property
    def mentor_fallback(self) -> tuple[str, str] | None:
        """Install-level (provider, key) fallback for the mentor, or None.

        Prefers OpenAI when an OPENAI_API_KEY is set (covers OpenAI-compatible
        gateways), else Anthropic. Only used when a user has no in-app key.
        """
        if self.openai_api_key:
            return ("openai", self.openai_api_key)
        if self.anthropic_api_key:
            return ("anthropic", self.anthropic_api_key)
        return None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    def insecure_defaults(self) -> list[str]:
        """Return the names of any security secret still set to its placeholder."""
        bad: list[str] = []
        # An empty/short secret is as bad as the placeholder: the Fernet key would
        # derive from a guessable string (e.g. sha256("")), and a short JWT secret
        # is brute-forceable. `make env` used to write an empty MASTER_KEY when the
        # host python lacked `cryptography`, so reject that explicitly.
        if (
            self.jwt_secret == "change-me-to-a-long-random-hex-string"
            or len(self.jwt_secret.strip()) < 16
        ):
            bad.append("JWT_SECRET")
        if self.master_key == "change-me-fernet-key" or len(self.master_key.strip()) < 16:
            bad.append("MASTER_KEY")
        return bad

    def assert_secure(self) -> None:
        """Fail closed if shipped with placeholder secrets.

        A default MASTER_KEY makes 'encrypted at rest' meaningless (the Fernet key
        derives from a public string), and a default JWT_SECRET lets anyone forge
        tokens. Refuse to boot unless the operator explicitly opts into insecure
        defaults (ALLOW_INSECURE_DEFAULTS=true) for local development.
        """
        bad = self.insecure_defaults()
        if bad and not self.allow_insecure_defaults:
            raise RuntimeError(
                "Refusing to start with placeholder secret(s): "
                f"{', '.join(bad)}. Set them to strong random values in .env "
                "(see `make env`), or set ALLOW_INSECURE_DEFAULTS=true for local dev only."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
