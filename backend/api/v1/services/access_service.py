from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from starlette.concurrency import run_in_threadpool

from backend.api.security import ScryptPasswordHasher
from backend.api.v1.schemas.access import (
    AccountCreate,
    ActivityRead,
    CompanyCreate,
    CompanySummary,
    PlatformOverview,
)
from backend.api.v1.schemas.auth import SignupRequest
from backend.db.company_fleet import company_fleet_session, provision_company_fleet
from backend.db.models.auth_session import AuthSession
from backend.db.models.company import AccessEvent, Company
from backend.db.models.user import User
from backend.db.models.vehicle import Vehicle

_MEMBER_ROLES = frozenset({"operator", "viewer", "truck"})
MANAGED_ROLES = {
    "super_admin": _MEMBER_ROLES | {"admin", "sub_admin"},
    "admin": _MEMBER_ROLES | {"sub_admin"},
    "sub_admin": _MEMBER_ROLES,
}


class AccessService:
    def __init__(self, session: AsyncSession, actor: User):
        self.session = session
        self.actor = actor
        self.roles = MANAGED_ROLES[actor.role]

    async def company(self, company_id: str) -> Company:
        if self.actor.role != "super_admin" and self.actor.company_id != company_id:
            raise HTTPException(404, "COMPANY_NOT_FOUND")
        company = await self.session.get(Company, company_id)
        if company is None:
            raise HTTPException(404, "COMPANY_NOT_FOUND")
        return company

    async def create_company(self, payload: CompanyCreate) -> Company:
        company = Company(name=payload.name)
        self.session.add(company)
        await self.session.flush()
        await self._create_account(company.company_id, payload.admin, "admin", None)
        await provision_company_fleet(self.session, company.company_id)
        await self.session.commit()
        return company

    async def accounts(self, company_id: str, limit: int, offset: int) -> tuple[list[User], int]:
        await self.company(company_id)
        query = select(User).where(User.company_id == company_id)
        count = (await self.session.execute(
            select(func.count()).select_from(query.subquery())
        )).scalar_one()
        rows = await self.session.scalars(
            query.order_by(User.created_at.desc(), User.user_id).limit(limit).offset(offset)
        )
        return list(rows.all()), count

    async def create_account(self, company_id: str, payload: AccountCreate) -> User:
        await self.company(company_id)
        if payload.role not in self.roles:
            raise HTTPException(403, "INSUFFICIENT_PERMISSIONS")
        if (payload.role == "truck") != bool(payload.vehicle_id):
            raise HTTPException(422, "ONLY_TRUCK_ACCOUNTS_REQUIRE_A_VEHICLE")
        if payload.vehicle_id:
            async with company_fleet_session(company_id) as fleet:
                if await fleet.get(Vehicle, payload.vehicle_id) is None:
                    raise HTTPException(404, "VEHICLE_NOT_FOUND")
        account = await self._create_account(
            company_id, payload, payload.role, payload.vehicle_id
        )
        await self.session.commit()
        return account

    async def _create_account(
        self, company_id: str, credentials: SignupRequest, role: str, vehicle_id: str | None
    ) -> User:
        if not credentials.full_name.strip():
            raise HTTPException(422, "FULL_NAME_REQUIRED")
        password_hash = await run_in_threadpool(ScryptPasswordHasher().hash, credentials.password)
        account = User(
            company_id=company_id,
            email=credentials.email,
            full_name=credentials.full_name.strip(),
            password_hash=password_hash,
            role=role,
            vehicle_id=vehicle_id,
        )
        self.session.add(account)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise HTTPException(409, "EMAIL_EXISTS") from exc
            raise
        self._record(account, "account_created")
        return account

    async def change_status(self, company_id: str, user_id: str, is_active: bool) -> User:
        await self.company(company_id)
        account = await self.session.scalar(
            select(User)
            .where(User.user_id == user_id, User.company_id == company_id)
            .with_for_update()
        )
        if account is None:
            raise HTTPException(404, "ACCOUNT_NOT_FOUND")
        if account.role not in self.roles:
            raise HTTPException(403, "INSUFFICIENT_PERMISSIONS")
        if account.is_active != is_active:
            account.is_active = is_active
            if not is_active:
                await self.session.execute(
                    update(AuthSession)
                    .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
                    .values(revoked_at=datetime.now(timezone.utc))
                )
            self._record(account, "account_enabled" if is_active else "account_disabled")
            await self.session.commit()
        return account

    def _record(self, account: User, action: str) -> None:
        self.session.add(AccessEvent(
            company_id=account.company_id,
            actor_id=self.actor.user_id,
            target_id=account.user_id,
            action=action,
        ))

    async def overview(self) -> PlatformOverview:
        companies = (await self.session.execute(
            select(
                Company.company_id, Company.name, Company.created_at,
                func.count(User.user_id).label("account_count"),
                func.count(User.user_id).filter(User.is_active).label("active_count"),
            )
            .outerjoin(User, Company.company_id == User.company_id)
            .group_by(Company.company_id)
            .order_by(Company.name, Company.company_id)
        )).mappings().all()
        roles = dict((await self.session.execute(
            select(User.role, func.count()).where(User.is_active).group_by(User.role)
        )).tuples().all())
        actor = aliased(User)
        target = aliased(User)
        activity = (await self.session.execute(
            select(
                AccessEvent.event_id, Company.name.label("company_name"),
                actor.full_name.label("actor_name"), target.full_name.label("account_name"),
                AccessEvent.action, AccessEvent.created_at,
            )
            .join(Company, Company.company_id == AccessEvent.company_id)
            .join(actor, actor.user_id == AccessEvent.actor_id)
            .join(target, target.user_id == AccessEvent.target_id)
            .order_by(AccessEvent.created_at.desc(), AccessEvent.event_id.desc())
            .limit(20)
        )).mappings().all()
        return PlatformOverview(
            company_count=len(companies),
            account_count=sum(row["account_count"] for row in companies),
            active_count=sum(row["active_count"] for row in companies),
            platform_admin_count=roles.get("super_admin", 0),
            roles={role: count for role, count in roles.items() if role != "super_admin"},
            companies=[CompanySummary.model_validate(row) for row in companies],
            activity=[ActivityRead.model_validate(row) for row in activity],
        )
