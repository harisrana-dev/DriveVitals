import httpx, asyncio, json, websockets
A="http://localhost:8000/api/v1"
def login(e,p):
    r=httpx.post(A+"/auth/login",json={"email":e,"password":p}); return r.status_code, (r.json()["data"]["token"] if r.status_code==200 else None), r.json()
def H(t): return {"Authorization":"Bearer "+t}
out=[]
def rec(name, expected, got): out.append((name,expected,got)); print(f"{name} | expected {expected} | got {got}")
_,adm,_=login("admin@demo.test","Demo#Pass2026"); _,ops,_=login("operator@demo.test","Demo#Pass2026"); _,vw,_=login("viewer@demo.test","Demo#Pass2026")
_,sa,_=login("superadmin@drivevitals.test","SuperAdmin#2026"); _,ll,_=login("admin@lahorelogistics.test","Company#Pass2026"); _,truck,_=login("truck1@lahorelogistics.test","Company#Pass2026")
c,_,b=login("admin@demo.test","wrong-password"); rec("EV-01 login wrong password",401,f"{c} {b.get('detail')}")
c,_,b=login("nobody@demo.test","wrong-password"); rec("EV-02 login unknown email (same error, no enumeration)",401,f"{c} {b.get('detail')}")
rec("EV-03 /auth/me without token",401,httpx.get(A+"/auth/me").status_code)
rec("EV-04 /auth/me with valid token (admin)",200,httpx.get(A+"/auth/me",headers=H(adm)).json()["data"]["role"])
rec("EV-05 viewer lists vehicles",200,httpx.get(A+"/vehicles",headers=H(vw)).status_code)
rec("EV-06 viewer POST /vehicles",403,httpx.post(A+"/vehicles",headers=H(vw),json={"registration_number":"X1","vin":"V1","manufacturer":"a","model":"b","year":2020}).status_code)
rec("EV-07 anonymous POST /vehicles",401,httpx.post(A+"/vehicles",json={}).status_code)
rec("EV-08 operator GET /settings",403,httpx.get(A+"/settings",headers=H(ops)).status_code)
rec("EV-09 admin GET /settings",200,httpx.get(A+"/settings",headers=H(adm)).status_code)
rec("EV-10 viewer POST digital-twin/reset",403,httpx.post(A+"/digital-twin/reset",headers=H(vw)).status_code)
r=httpx.post(A+"/vehicles",headers=H(adm),json={"registration_number":"DUP-1","vin":"VINDUP00000000001","manufacturer":"Hino","model":"300","year":2021}); 
r2=httpx.post(A+"/vehicles",headers=H(adm),json={"registration_number":"DUP-1","vin":"VINDUP00000000002","manufacturer":"Hino","model":"300","year":2021})
rec("EV-11 duplicate registration number (first / second)","201 / 409",f"{r.status_code} / {r2.status_code}")
rec("EV-12 operator creates account (admin-only management)",403,httpx.post(A+"/access/companies/00000000-0000-0000-0000-000000000001/accounts",headers=H(ops),json={"email":"x@y.test","password":"Password#12345","full_name":"X","role":"viewer"}).status_code)
rec("EV-13 company admin reads another company",404,httpx.get(A+"/access/companies/00000000-0000-0000-0000-000000000001",headers=H(ll)).status_code)
rec("EV-14 company admin creates company (super-admin only)",403,httpx.post(A+"/access/companies",headers=H(ll),json={"name":"X","admin":{"email":"z@z.test","password":"Password#12345","full_name":"Z"}}).status_code)
rec("EV-15 super admin overview",200,httpx.get(A+"/access/overview",headers=H(sa)).status_code)
rec("EV-16 truck account reads assigned vehicle",200,httpx.get(A+"/access/assigned-vehicle",headers=H(truck)).status_code)
rec("EV-17 truck account lists fleet vehicles",403,httpx.get(A+"/vehicles",headers=H(truck)).status_code)
nd=len(httpx.get(A+"/vehicles?limit=100",headers=H(adm)).json()["data"]); nl=len(httpx.get(A+"/vehicles?limit=100",headers=H(ll)).json()["data"])
rec("EV-18 vehicles visible: demo company / Lahore company","7 / 3",f"{nd} / {nl}")
a=httpx.get(A+"/alerts?limit=5",headers=H(adm)).json(); print("alerts sample",json.dumps(a)[:300])
async def ws(path,tok):
    try:
        async with websockets.connect(f"ws://localhost:8000{path}"+(f"?token={tok}" if tok else "")) as w:
            m=await asyncio.wait_for(w.recv(),timeout=12); return "open, first message: "+ (json.loads(m).get("type") or list(json.loads(m).keys())[0] if m else "")
    except websockets.exceptions.ConnectionClosed as e: return f"closed code {e.code}"
    except Exception as e: return f"{type(e).__name__}: {str(e)[:80]}"
async def main():
    rec("EV-19 /ws/dashboard without token","4401 close",await ws("/ws/dashboard",None))
    rec("EV-20 /ws/dashboard with invalid token","4401 close",await ws("/ws/dashboard","bad"))
    rec("EV-21 /ws/dashboard viewer token","open + snapshot",await ws("/ws/dashboard",vw))
    rec("EV-22 /ws/dashboard truck token","rejected",await ws("/ws/dashboard",truck))
    async with websockets.connect(f"ws://localhost:8000/ws/dashboard?token={ll}") as w:
        m=json.loads(await asyncio.wait_for(w.recv(),timeout=15)); s=json.dumps(m)
        import re; ids=set(re.findall(r'"vehicle_id": ?"([^"]+)"',s)); rec("EV-23 Lahore dashboard socket vehicle ids (no demo V-1xx)","only LL vehicles",f"{len(ids)} ids; any V-10x: {any(i.startswith('V-') for i in ids)}")
    async with websockets.connect(f"ws://localhost:8000/ws/dashboard?token={adm}") as w:
        m=json.loads(await asyncio.wait_for(w.recv(),timeout=15)); s=json.dumps(m)
        ids=set(re.findall(r'"vehicle_id": ?"([^"]+)"',s)); rec("EV-24 Demo dashboard socket vehicle ids","6 demo vehicles",f"{len(ids)} ids: {sorted(ids)[:7]}")
asyncio.run(main())
# logout revocation
c,t,_=login("viewer@demo.test","Demo#Pass2026"); httpx.post(A+"/auth/logout",headers=H(t)); rec("EV-25 token after logout","401",httpx.get(A+"/auth/me",headers=H(t)).status_code)
json.dump(out,open("evidence.json","w"),indent=1)
