from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.v1.dependencies import (
    require_account_manager,
    require_role,
    require_super_admin,
)
from backend.api.v1.schemas.access import (
    AccountCreate,
    AccountRead,
    AccountStatusUpdate,
    CompanyCreate,
    CompanyRead,
    PlatformOverview,
)
from backend.api.v1.schemas.common import PaginatedResponse, Response
from backend.api.v1.schemas.vehicle import VehicleRead
from backend.api.v1.services.access_service import AccessService
from backend.db.company_fleet import company_fleet_session
from backend.db.models.user import User
from backend.db.models.vehicle import Vehicle
from backend.db.repositories.vehicle_repository import VehicleRepository
from backend.db.session import get_session

router = APIRouter(prefix="/access", tags=["Access management"])
require_truck = require_role("truck")


async def get_access_service(
    user: User = Depends(require_account_manager),
    session: AsyncSession = Depends(get_session),
) -> AccessService:
    return AccessService(session, user)


@router.get("/overview", response_model=Response[PlatformOverview])
async def overview(
    user: User = Depends(require_super_admin),
    service: AccessService = Depends(get_access_service),
):
    return Response(data=await service.overview())


@router.post("/companies", response_model=Response[CompanyRead], status_code=201)
async def create_company(
    payload: CompanyCreate,
    user: User = Depends(require_super_admin),
    service: AccessService = Depends(get_access_service),
):
    return Response(data=CompanyRead.model_validate(await service.create_company(payload)))


@router.get("/companies/{company_id}", response_model=Response[CompanyRead])
async def get_company(company_id: str, service: AccessService = Depends(get_access_service)):
    return Response(data=CompanyRead.model_validate(await service.company(company_id)))


@router.get("/companies/{company_id}/accounts", response_model=PaginatedResponse[AccountRead])
async def list_accounts(
    company_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: AccessService = Depends(get_access_service),
):
    accounts, count = await service.accounts(company_id, limit, offset)
    return PaginatedResponse(data=[AccountRead.model_validate(account) for account in accounts], count=count)


@router.post("/companies/{company_id}/accounts", response_model=Response[AccountRead], status_code=201)
async def create_account(
    company_id: str,
    payload: AccountCreate,
    service: AccessService = Depends(get_access_service),
):
    return Response(data=AccountRead.model_validate(await service.create_account(company_id, payload)))


@router.patch("/companies/{company_id}/accounts/{user_id}", response_model=Response[AccountRead])
async def change_account_status(
    company_id: str,
    user_id: str,
    payload: AccountStatusUpdate,
    service: AccessService = Depends(get_access_service),
):
    account = await service.change_status(company_id, user_id, payload.is_active)
    return Response(data=AccountRead.model_validate(account))


@router.get("/assigned-vehicle", response_model=Response[VehicleRead])
async def assigned_vehicle(user: User = Depends(require_truck)):
    async with company_fleet_session(user.company_id) as session:
        vehicle = await session.get(Vehicle, user.vehicle_id)
        if vehicle is None:
            raise HTTPException(404, "VEHICLE_NOT_FOUND")
        return Response(data=VehicleRead.model_validate(vehicle))


@router.get("/companies/{company_id}/vehicles", response_model=PaginatedResponse[VehicleRead])
async def list_assignment_vehicles(
    company_id: str,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: AccessService = Depends(get_access_service),
):
    await service.company(company_id)
    async with company_fleet_session(company_id) as session:
        vehicles, count = await VehicleRepository(session).list(limit, offset)
        return PaginatedResponse(data=[VehicleRead.model_validate(row) for row in vehicles], count=count)
