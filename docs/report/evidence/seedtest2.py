import hashlib
from datetime import datetime, timezone, timedelta
from backend.fleet.config.fleet_factory import FleetFactory
from backend.fleet.runtime.vehicle_runner import VehicleRunner
from backend.fleet.models.trip import Trip
def run(seed):
    cfg=FleetFactory.from_config(); a=cfg.assignments[0]
    v=next(x for x in cfg.vehicles if x.vehicle_id==a.vehicle_id); d=next(x for x in cfg.drivers if x.driver_id==a.driver_id); r=next(x for x in cfg.routes if x.route_id==a.route_id)
    t=Trip(trip_id="T",vehicle_id=v.vehicle_id,driver_id=d.driver_id,route_id=r.route_id)
    vr=VehicleRunner(vehicle=v,driver=d,route=r,trip=t,run_seed=seed); t0=datetime(2026,1,1,tzinfo=timezone.utc); vr.start(t0); rows=[]
    for i in range(300):
        s=vr.tick(t0+timedelta(seconds=i)); rows.append((round(s.speed_kmh,3),round(s.rpm,1),round(s.coolant_temp_c if hasattr(s,'coolant_temp_c') else 0,2)))
    return hashlib.sha256(repr(rows).encode()).hexdigest()[:16]
print("in-process: seed777 run1",run(777),"run2",run(777),"seed778",run(778))
