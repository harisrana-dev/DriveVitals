from uuid import uuid4

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base, TimestampMixin

LEGACY_COMPANY_ID = "00000000-0000-0000-0000-000000000001"


class Company(TimestampMixin, Base):
    __tablename__ = "companies"

    company_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)


class AccessEvent(TimestampMixin, Base):
    __tablename__ = "access_events"

    event_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.company_id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.user_id"))
    target_id: Mapped[str] = mapped_column(ForeignKey("users.user_id"))
    action: Mapped[str] = mapped_column(String(40))
