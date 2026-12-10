"""Provision the first platform administrator from deployment configuration."""

import os
from dataclasses import dataclass

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.security import ScryptPasswordHasher
from backend.api.v1.schemas.auth import SignupRequest
from backend.db.models.user import User
from backend.db.repositories import UserRepository

BOOTSTRAP_EMAIL_ENV = "BOOTSTRAP_ADMIN_EMAIL"
BOOTSTRAP_PASSWORD_ENV = "BOOTSTRAP_ADMIN_PASSWORD"
BOOTSTRAP_NAME_ENV = "BOOTSTRAP_ADMIN_NAME"

_BOOTSTRAP_ENV_VARS = (
    BOOTSTRAP_EMAIL_ENV,
    BOOTSTRAP_PASSWORD_ENV,
    BOOTSTRAP_NAME_ENV,
)

_hasher = ScryptPasswordHasher()


class AdminBootstrapConfigError(Exception):
    """Raised when the bootstrap environment is incomplete."""


@dataclass(frozen=True)
class BootstrapConfig:
    email: str
    password: str
    full_name: str


@dataclass(frozen=True)
class AdminBootstrapResult:
    created: bool
    reason: str
    email: str | None = None


def read_bootstrap_config() -> BootstrapConfig | None:
    """Read the bootstrap environment, or ``None`` when it is unconfigured.

    Raises :class:`AdminBootstrapConfigError` when only some variables are
    configured — a partial configuration is a deployment error.
    """
    values = {
        name: os.environ.get(name, "").strip()
        for name in _BOOTSTRAP_ENV_VARS
    }
    configured = {name: value for name, value in values.items() if value}

    if not configured:
        return None

    missing = [name for name in _BOOTSTRAP_ENV_VARS if not values[name]]
    if missing:
        raise AdminBootstrapConfigError(
            "BOOTSTRAP_ADMIN_* environment is partially configured; "
            f"missing: {', '.join(missing)}. Configure all three "
            "variables or remove them."
        )

    return BootstrapConfig(
        email=values[BOOTSTRAP_EMAIL_ENV].lower(),
        password=values[BOOTSTRAP_PASSWORD_ENV],
        full_name=values[BOOTSTRAP_NAME_ENV],
    )


async def bootstrap_admin(session: AsyncSession) -> AdminBootstrapResult:
    """Provision the first administrator when appropriate. Idempotent."""
    config = read_bootstrap_config()
    if config is None:
        return AdminBootstrapResult(
            created=False,
            reason="not_configured",
        )

    await session.execute(text("SELECT pg_advisory_xact_lock(962471220)"))
    repository = UserRepository(session)
    if await session.scalar(select(User.user_id).where(User.role == "super_admin").limit(1)):
        return AdminBootstrapResult(
            created=False,
            reason="super_admin_exists",
        )

    if await repository.find_by_email(config.email) is not None:
        return AdminBootstrapResult(created=False, reason="bootstrap_email_in_use")
    try:
        SignupRequest(email=config.email, password=config.password, full_name=config.full_name)
    except ValidationError:
        raise AdminBootstrapConfigError("Invalid bootstrap email, password, or full name.") from None

    user = await repository.create(
        email=config.email,
        password_hash=_hasher.hash(config.password),
        full_name=config.full_name,
        role="super_admin",
    )
    await session.commit()

    return AdminBootstrapResult(
        created=True,
        reason="created",
        email=user.email,
    )
