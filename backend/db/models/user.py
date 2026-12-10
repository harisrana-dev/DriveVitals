from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base, TimestampMixin
from backend.db.models.company import LEGACY_COMPANY_ID


class User(TimestampMixin, Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('super_admin', 'admin', 'sub_admin', 'operator', 'viewer', 'truck')",
            name="ck_users_role",
        ),
        CheckConstraint(
            "(role = 'super_admin') = (company_id IS NULL)",
            name="ck_users_company_scope",
        ),
        CheckConstraint(
            "(role = 'truck') = (vehicle_id IS NOT NULL)",
            name="ck_users_truck_assignment",
        ),
    )

    user_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="operator",
    )
    company_id: Mapped[str | None] = mapped_column(
        ForeignKey("companies.company_id"), index=True,
        default=lambda context: (
            None if context.get_current_parameters().get("role") == "super_admin"
            else LEGACY_COMPANY_ID
        ),
    )
    vehicle_id: Mapped[str | None] = mapped_column(String(36))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
