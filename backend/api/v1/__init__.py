from fastapi import APIRouter, Depends

from backend.api.v1.dependencies import require_fleet_user, require_legacy_admin
from backend.api.v1.routers.access import router as access_router

from backend.api.v1.routers import (
    analytics_router,
    alerts_router,
    auth_router,
    digital_twin_router,
    driver_statistics_router,
    drivers_router,
    maintenance_router,
    routes_router,
    settings_router,
    system_router,
    telemetry_router,
    trips_router,
    vehicle_health_router,
    vehicles_router,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(analytics_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(auth_router)
api_router.include_router(access_router)
api_router.include_router(digital_twin_router, dependencies=[Depends(require_legacy_admin)])
api_router.include_router(vehicles_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(drivers_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(routes_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(trips_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(telemetry_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(vehicle_health_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(driver_statistics_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(maintenance_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(alerts_router, dependencies=[Depends(require_fleet_user)])
api_router.include_router(settings_router, dependencies=[Depends(require_legacy_admin)])
api_router.include_router(system_router)

__all__ = ["api_router"]
