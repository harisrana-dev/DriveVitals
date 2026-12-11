from types import SimpleNamespace

import pytest
from sqlalchemy.schema import DropSchema

from backend.api.websocket.security import authenticate_ws
from backend.db.company_fleet import fleet_schema
from tests.api.conftest import (
    _create_user_with_session,
    test_engine as db_engine,
    test_session_factory as db_session_factory,
)

PASSWORD = "test-password-123"


def credentials(name):
    return {"email": f"{name.lower()}@rbac.test", "full_name": name, "password": PASSWORD}


class AccessApi:
    def __init__(self, client, token=None):
        self.client = client
        self.token = token

    async def request(self, method, path, status=200, **kwargs):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        response = await self.client.request(method, f"/api/v1{path}", headers=headers, **kwargs)
        assert response.status_code == status, response.text
        return response.json().get("data")

    async def login_as(self, name):
        data = await self.request("POST", "/auth/login", json={
            "email": credentials(name)["email"], "password": PASSWORD,
        })
        return AccessApi(self.client, data["token"])


@pytest.fixture
async def companies(anonymous_client):
    platform = AccessApi(anonymous_client, await _create_user_with_session("super_admin"))
    created = []
    try:
        for name in ("Atlas", "Beacon"):
            company = await platform.request("POST", "/access/companies", 201, json={
                "name": name, "admin": credentials(name),
            })
            created.append(company["company_id"])
        yield platform, *created
    finally:
        async with db_engine.begin() as connection:
            for company_id in created:
                await connection.execute(DropSchema(fleet_schema(company_id), cascade=True, if_exists=True))


async def test_company_roles_and_fleet_access_are_isolated(companies):
    platform, atlas_id, beacon_id = companies
    atlas = await platform.login_as("Atlas")
    beacon = await platform.login_as("Beacon")
    atlas_accounts = f"/access/companies/{atlas_id}/accounts"

    await atlas.request("GET", "/access/overview", 403)
    await beacon.request("GET", atlas_accounts, 404)
    await atlas.request("GET", f"/access/companies/{beacon_id}/vehicles", 404)
    await atlas.request("GET", "/digital-twin/status", 403)
    async with db_session_factory() as session:
        websocket = SimpleNamespace(query_params={"token": atlas.token})
        assert await authenticate_ws(websocket, session) is None
    await platform.request("GET", "/vehicles", 403)
    await atlas.request("POST", atlas_accounts, 403, json={**credentials("Escalation"), "role": "admin"})
    await atlas.request("POST", atlas_accounts, 201, json={**credentials("Coordinator"), "role": "sub_admin"})

    coordinator = await platform.login_as("Coordinator")
    await coordinator.request("POST", atlas_accounts, 403, json={
        **credentials("Escalation"), "role": "sub_admin",
    })
    vehicle = {
        "registration_number": "REG-RBAC",
        "vin": "VIN-RBAC",
        "manufacturer": "Example",
        "model": "Delivery truck",
        "year": 2024,
    }
    atlas_vehicle = await coordinator.request("POST", "/vehicles", 201, json=vehicle)
    beacon_vehicle = await beacon.request("POST", "/vehicles", 201, json=vehicle)
    await beacon.request("GET", f"/vehicles/{atlas_vehicle['vehicle_id']}", 404)
    assert [row["vehicle_id"] for row in await atlas.request("GET", "/vehicles")] == [
        atlas_vehicle["vehicle_id"]
    ]

    truck_credentials = {**credentials("Driver"), "role": "truck"}
    await coordinator.request("POST", atlas_accounts, 404, json={
        **truck_credentials, "vehicle_id": beacon_vehicle["vehicle_id"],
    })
    driver = await coordinator.request("POST", atlas_accounts, 201, json={
        **truck_credentials, "vehicle_id": atlas_vehicle["vehicle_id"],
    })
    truck = await platform.login_as("Driver")
    await truck.request("GET", "/vehicles", 403)
    assert (await truck.request("GET", "/access/assigned-vehicle"))["vehicle_id"] == atlas_vehicle["vehicle_id"]

    account_path = f"{atlas_accounts}/{driver['user_id']}"
    await coordinator.request("PATCH", account_path, json={"is_active": False})
    await truck.request("GET", "/access/assigned-vehicle", 401)
    await atlas.request("PATCH", account_path, json={"is_active": True})
    await truck.request("GET", "/access/assigned-vehicle", 401)

    overview = await platform.request("GET", "/access/overview")
    assert overview["company_count"] == 3
    assert overview["platform_admin_count"] == 1
    assert overview["roles"]["truck"] == 1
    assert {"account_created", "account_enabled", "account_disabled"} <= {
        event["action"] for event in overview["activity"]
    }
