from sqlalchemy import func, select

from backend.db.models.user import User
from backend.db.repositories.base_repository import BaseRepository


class UserRepository(BaseRepository):
    async def count_all(self) -> int:
        result = await self._session.execute(
            select(func.count(User.user_id))
        )
        return result.scalar_one()

    async def find_by_email(self, email: str, *, lock: bool = False) -> User | None:
        query = select(User).where(User.email == email)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def find_by_id(self, user_id: str) -> User | None:
        result = await self._session.execute(
            select(User).where(User.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        email: str,
        password_hash: str,
        full_name: str,
        role: str = "operator",
    ) -> User:
        user = User(
            email=email,
            password_hash=password_hash,
            full_name=full_name,
            role=role,
        )
        self._session.add(user)
        await self._session.flush()
        return user