import httpx, time, statistics, asyncio, json, websockets
A="http://localhost:8000/api/v1"
t=httpx.post(A+"/auth/login",json={"email":"admin@demo.test","password":"Demo#Pass2026"}).json()["data"]["token"]
H={"Authorization":"Bearer "+t}
def bench(path,n=300):
    c=httpx.Client(headers=H); lat=[]
    for _ in range(20): c.get(A+path)
    for _ in range(n):
        s=time.perf_counter(); r=c.get(A+path); lat.append((time.perf_counter()-s)*1000); assert r.status_code==200
    lat.sort(); return dict(n=n,p50=round(statistics.median(lat),1),p95=round(lat[int(n*.95)-1],1),max=round(lat[-1],1))
res={"vehicles":bench("/vehicles"),"trips":bench("/trips?limit=20"),"analytics_fleet":None}
async def ws():
    ts=[]
    async with websockets.connect(f"ws://localhost:8000/ws/dashboard?token={t}") as w:
        for _ in range(25):
            await w.recv(); ts.append(time.perf_counter())
    d=[b-a for a,b in zip(ts,ts[1:])]; d.sort()
    return dict(messages=len(ts),mean=round(statistics.mean(d),2),p95=round(d[int(len(d)*.95)-1],2),max=round(d[-1],2))
res["ws_dashboard_interval_s"]=asyncio.run(ws())
res["runs"]=httpx.get(A+"/digital-twin/status",headers=H).json()["data"]
json.dump(res,open("measure.json","w"),indent=1); print(json.dumps(res,indent=1))
