from uuid import UUID

from sqlalchemy.schema import CreateSchema
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.base import Base
from backend.db.models.company import LEGACY_COMPANY_ID
from backend.db.session import engine

_SHARED_TABLES = {"companies", "access_events", "users", "auth_sessions", "system_settings"}


def fleet_schema(company_id: str) -> str:
    return "public" if company_id == LEGACY_COMPANY_ID else f"fleet_{UUID(company_id).hex}"


def company_fleet_session(company_id: str) -> AsyncSession:
    return AsyncSession(
        bind=engine.execution_options(schema_translate_map={None: fleet_schema(company_id)}),
        expire_on_commit=False,
    )


async def provision_company_fleet(session: AsyncSession, company_id: str) -> None:
    """Create a company's fleet tables in the same transaction as its accounts."""
    schema = fleet_schema(company_id)
    connection = await session.connection()
    await connection.execute(CreateSchema(schema))
    scoped = await connection.execution_options(schema_translate_map={None: schema})
    tables = [table for table in Base.metadata.sorted_tables if table.name not in _SHARED_TABLES]
    try:
        await scoped.run_sync(lambda conn: Base.metadata.create_all(conn, tables=tables))
    finally:
        await scoped.execution_options(schema_translate_map=None)
