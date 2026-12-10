from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated


class VehicleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vehicle_id: str
    registration_number: str
    vin: str
    manufacturer: str
    model: str
    year: int
    fuel_type: str
    status: str
    created_at: datetime
    updated_at: datetime

Registration = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class FleetVehicleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    registration_number: Registration
    vin: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=17)]
    manufacturer: Registration
    model: Registration
    year: int = Field(ge=1980, le=2100)
    fuel_type: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)] = "diesel"
