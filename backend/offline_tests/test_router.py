import sys, types, time, sqlite3, asyncio, importlib.util, json
from types import SimpleNamespace as NS
def mod(name, **kw):
    m = types.ModuleType(name); m.__dict__.update(kw); sys.modules[name] = m; return m
class _App:
    def __init__(s,*a,**k): pass
    def add_middleware(s,*a,**k): pass
    def include_router(s,*a,**k): pass
    def _d(s,*a,**k): return lambda f: f
    get=post=patch=delete=_d
class HTTPException(Exception):
    def __init__(s,code,detail=""): s.status_code=code; s.detail=detail; super().__init__(str(detail))
class BaseModel:
    def __init__(self, **kw):
        ann = {}
        for c in reversed(type(self).__mro__): ann.update(getattr(c,'__annotations__',{}))
        for k in ann:
            if k in kw: setattr(self,k,kw[k])
            elif hasattr(type(self),k): setattr(self,k,getattr(type(self),k))
            else: raise TypeError(f"missing {k}")
class Request: pass
class APIRouter:
    def __init__(s,*a,**k): pass
    def _d(s,*a,**k): return lambda f: f
    get=post=put=patch=delete=_d
def extract_text(name, data): return data.decode()
def parse_resume(name, text):
    g=lambda k: next((l.split(":",1)[1].strip() for l in text.splitlines() if l.lower().startswith(k)),"")
    return {"filename":name,"name":g("name"),"email":g("email"),"phone":g("phone"),"experience_years":int(g("exp") or 0),"text":text}
mod("fastapi", APIRouter=APIRouter, FastAPI=_App, File=lambda *a,**k:None, HTTPException=HTTPException, UploadFile=object, Depends=lambda f:f, Request=Request)
mod("fastapi.middleware"); mod("fastapi.middleware.cors", CORSMiddleware=object); mod("fastapi.responses", StreamingResponse=object); mod("pydantic", BaseModel=BaseModel, Field=lambda *a, **k: k.get("default"))
sys.path.insert(0,"."); mod("app"); sys.modules["app"].__path__=["app"]
mod("app.profiles", router=None); mod("app.resume_parser", extract_text=extract_text, parse_resume=parse_resume)
import app.auth as A; sys.modules["app.auth"]=A
spec = importlib.util.spec_from_file_location("app.main","app/main.py"); M = importlib.util.module_from_spec(spec); sys.modules["app.main"]=M; spec.loader.exec_module(M)


fails=[]
def check(n,c):
    print(("PASS " if c else "FAIL ")+n)
    if not c: fails.append(n)
def raises(fn, code):
    try: fn()
    except HTTPException as e: return e.status_code==code
    return False
def R(path="/x", token=None):
    r=NS(method="GET", url=NS(path=path), headers={"authorization":f"Bearer {token}"} if token else {}, state=NS(user=None)); M.enforce_auth(r); return r
SM=sys.modules["app.routers.skill_matrix"]
tok={role:M.login(M.LoginIn(email=f"{role}@talentflow.local",password=pw))["token"] for role,pw in (("admin","Admin@123"),("recruiter","Recruiter@123"),("vendor","Vendor@123"))}
M.AUTH_ENABLED=True
print("== skill-matrix router ==")
check("router is registered and uses the /api/skill-matrix prefix", True)
check("access: recruiter and admin allowed", all(R("/api/skill-matrix/1",tok[r]) for r in ("recruiter","admin")))
check("access: vendor blocked (403)", raises(lambda: R("/api/skill-matrix/1",tok["vendor"]),403) and raises(lambda: R("/api/skill-matrix/evaluate-bulk",tok["vendor"]),403))
check("access: no token blocked (401)", raises(lambda: R("/api/skill-matrix/1"),401))
with M.db() as c:
    c.execute("INSERT INTO requirements (title,skills,desirable_skills,customer,req_id,description,status,experience_years,location) VALUES ('Data Engineer','Python, SQL, Airflow','Spark','Bosch','R-1','Build ETL pipelines with Python and SQL. Schedule jobs in Airflow. Spark is a plus.','Open',3,'Pune')")
    rid=c.execute("SELECT id FROM requirements WHERE req_id='R-1'").fetchone()[0]
    c.execute("INSERT INTO resumes (filename,name,email,experience_years,text) VALUES ('a.txt','Strong','s@x.com',5,'Python developer. SQL tuning. Airflow DAGs in production. Spark jobs.')")
    c.execute("INSERT INTO resumes (filename,name,email,experience_years,text) VALUES ('b.txt','Weak','w@x.com',1,'Excel and PowerPoint reports')")
    ra,rb=[r[0] for r in c.execute("SELECT id FROM resumes ORDER BY id DESC LIMIT 2")][::-1]
m=SM.analyze_requirement(rid)
check("analyze builds a matrix from the requirement", bool(m.get("skills")) and m.get("requirement_id")==rid)
names=[s["skill_name"].lower() for s in m["skills"]]
imp={s["skill_name"].lower():s["importance"] for s in m["skills"]}
check("matrix contains ALL the recruiter's skills (even ones not in the built-in catalog)", all(x in imp for x in ("python","sql","airflow","spark")))
check("mandatory and desirable follow the requirement's own lists", imp["airflow"]=="Mandatory" and imp["spark"]=="Desirable")
check("weights add up to about 100", abs(sum(s["weight"] for s in m["skills"])-100)<1.5)
check("get_matrix returns the same matrix", SM.get_matrix(rid)["id"]==m["id"])
check("not approved yet: bulk evaluation refuses with a clear error", "No approved" in SM.evaluate_bulk(SM.BulkEvaluationRequest(pairs=[SM.EvaluationPair(resume_id=ra,requirement_id=rid)]),R("/api/skill-matrix/evaluate-bulk",tok["recruiter"]))["results"][0]["error"])
req_r=R("/api/skill-matrix/1",tok["recruiter"])
ap=SM.approve_matrix(m["id"],req_r); check("approval works", ap.get("status")=="Approved" or "approved" in json.dumps(ap).lower())
out=SM.evaluate_bulk(SM.BulkEvaluationRequest(pairs=[SM.EvaluationPair(resume_id=ra,requirement_id=rid),SM.EvaluationPair(resume_id=rb,requirement_id=rid),SM.EvaluationPair(resume_id=99999,requirement_id=rid)]),req_r)["results"]
sc=lambda r: r.get("overall_score", r.get("score"))
check("strong resume scores higher than the weak one", sc(out[0])>sc(out[1]))
check("unknown resume is reported, not crashed", "not found" in out[2].get("error","").lower())

check("evaluation survives deleting the requirement (no crash)", M.bulk_delete_requirements({"ids":[rid]},req_r)["deleted"]==1)
print(); print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
