import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "apps/web/dist"
MIGRATIONS = ROOT / "apps/api/migrations"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ZOO_", extra="ignore", hide_input_in_errors=True, frozen=True
    )
    mode: Literal["dev", "test", "staging", "production"] = "production"
    database_url: SecretStr
    origin: str
    vault_key: SecretStr
    signing_key: SecretStr = Field(min_length=40)
    mailbox: Path | None = None
    smtp_host: str | None = None
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str | None = None
    bot_token: SecretStr | None = None
    webhook_secret: SecretStr | None = None
    registration: bool = False
    breeding: bool = False
    catalog: bool = False
    billing: Literal["off", "simulated", "telegram"] = "off"
    bot_network: Literal["sandbox", "live"] = "sandbox"
    pause_checkout: bool = False
    payment_terms: str = Field(
        default="test-terms", min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$"
    )
    checkout_users: SecretStr | None = None
    price: int = Field(default=0, ge=0, le=10000)
    approval: str | None = None
    welfare_approval: str | None = None
    billing_approval: str | None = None
    catalog_approval: str | None = None
    policy_version: str = "pilot-1"
    tile_url: str | None = None
    tile_attribution: str | None = None
    tile_quota: int = Field(default=0, ge=0, le=1000000)
    metrics_token: SecretStr | None = None

    @property
    def external(self) -> bool:
        return self.mode in ("production", "staging")

    @property
    def cookie(self) -> str:
        return "__Host-zooffer" if self.external else "zooffer"

    @model_validator(mode="after")
    def validate_environment(self) -> Self:
        Fernet(self.vault_key.get_secret_value())
        url = urlsplit(self.origin)
        if not url.hostname or url.username or self.origin != f"{url.scheme}://{url.netloc}":
            raise ValueError("origin must be a bare scheme and host")
        if not self.database_url.get_secret_value().startswith(("postgresql://", "postgres://")):
            raise ValueError("PostgreSQL required")
        if self.external:
            if url.scheme != "https" or self.mailbox or self.billing == "simulated":
                raise ValueError("require HTTPS, disable local inbox and simulated billing")
            if self.registration and not (self.approval and (self.smtp_host or self.bot_token)):
                raise ValueError("operator approval and identity channel required")
            if self.breeding and not (self.approval and self.welfare_approval):
                raise ValueError("operator and expert approval required")
            if self.catalog and not (self.approval and self.catalog_approval):
                raise ValueError("catalog approval required")
        elif url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("dev and test are loopback only")
        if self.smtp_host and not (
            self.external and self.smtp_user and self.smtp_password and self.mail_from
        ):
            raise ValueError("complete SMTP configuration required on external hosts")
        if self.billing == "simulated" and (self.mode != "test" or self.bot_network != "sandbox"):
            raise ValueError("simulation is isolated to tests")
        if self.checkout_users and not re.fullmatch(
            r"[1-9][0-9]{0,15}(,[1-9][0-9]{0,15})*", self.checkout_users.get_secret_value()
        ):
            raise ValueError("invalid checkout allowlist")
        if self.billing == "telegram" and (
            self.payment_terms == "test-terms"
            or (self.mode == "staging" and not self.checkout_users)
            or (self.mode == "production" and self.bot_network != "live")
            or not self.bot_token
            or not re.fullmatch(
                r"[1-9][0-9]{4,14}:[a-zA-Z0-9_-]{30,128}", self.bot_token.get_secret_value()
            )
        ):
            raise ValueError("approved terms, valid bot and explicit environment are required")
        if self.billing == "telegram" and not (
            self.external and self.approval and self.billing_approval
        ):
            raise ValueError("controlled checkout approval required")
        if self.billing != "off" and not (self.price and self.bot_token and self.webhook_secret):
            raise ValueError("incomplete billing configuration")
        if self.webhook_secret and not re.fullmatch(
            r"[A-Za-z0-9_-]{32,256}", self.webhook_secret.get_secret_value()
        ):
            raise ValueError("invalid webhook secret")
        if self.tile_url:
            host = urlsplit(self.tile_url).hostname or ""
            if not (
                self.tile_attribution
                and self.tile_quota
                and re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,63}", host)
                and not host.endswith((".local", ".internal", ".localhost", ".home", ".lan"))
                and ".." not in self.tile_url
                and re.fullmatch(
                    r"https://[a-z0-9.-]+/[a-zA-Z0-9_./-]*\{z\}/\{x\}/\{y\}\.png", self.tile_url
                )
            ):
                raise ValueError("provide approved HTTPS XYZ PNG template, attribution and quota")
        return self


@lru_cache
def settings() -> Settings:
    return Settings(_env_file=os.environ.get("ZOO_ENV_FILE"))
