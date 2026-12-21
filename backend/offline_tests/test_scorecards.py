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
tok={role:M.login(M.LoginIn(email=f"{role}@talentflow.local",password=pw))["token"] for role,pw in (("admin","Admin@123"),("recruiter","Recruiter@123"),("vendor","Vendor@123"))}
M.admin_create_user(M.UserCreate(name="Second Recruiter",email="rec2@x.com",password="Recruit2",role="recruiter"))
tok["rec2"]=M.login(M.LoginIn(email="rec2@x.com",password="Recruit2"))["token"]
M.AUTH_ENABLED=True
RC,RC2,AD=R("/api/interview/scorecards",tok["recruiter"]),R("/api/interview/scorecards",tok["rec2"]),R("/api/interview/scorecards",tok["admin"])
with M.db() as c:
    c.execute("INSERT INTO requirements (title,skills,desirable_skills,customer,req_id,description,status,experience_years,location) VALUES ('Data Engineer','Python, SQL, Airflow','Spark','Bosch','R-1','Build ETL pipelines with Python and SQL.','Open',3,'Pune')")
    rid=c.execute("SELECT id FROM requirements WHERE req_id='R-1'").fetchone()[0]
    c.execute("INSERT INTO resumes (filename,name,email,experience_years,text) VALUES ('a.txt','Asha','a@x.com',5,'Python SQL Airflow')"); ra=c.execute("SELECT last_insert_rowid()").fetchone()[0]
    c.execute("INSERT INTO resumes (filename,name,email,experience_years,text) VALUES ('b.txt','Bala','b@x.com',2,'Excel')"); rb=c.execute("SELECT last_insert_rowid()").fetchone()[0]
guide=M.interview_questions(rid,ra)
qids=[q["id"] for s in guide["sections"] for q in s["questions"]]
def save(req=RC,final=False,ratings=None,**kw):
    d=dict(requirement_id=rid,resume_id=ra,round=1,level=guide["level"],guide=guide,ratings=ratings if ratings is not None else {},notes="",final=final); d.update(kw)
    return M.save_scorecard(M.ScorecardSave(**d),req)
def scores(vals): return {qids[i]:{"score":v,"note":""} for i,v in enumerate(vals)}

print("== draft: save, reopen, update ==")
d=save(ratings={**scores([2,1,2,0]),qids[4]:{"score":None,"note":"asked about DAG retries"}},notes="Good start")
check("draft saved with numbers", d["status"]=="draft" and d["rated"]==4 and d["percent"]==62 and d["recommendation"]=="hold")
full=M.get_scorecard(d["id"])
check("reopening gives back the exact guide, ratings and notes", full["guide"]["sections"]==guide["sections"] and full["ratings"][qids[0]]["score"]==2 and full["ratings"][qids[4]]["note"]=="asked about DAG retries" and full["notes"]=="Good start")
check("a note without a score is kept but not counted", full["rated"]==4 and qids[4] in full["ratings"])
d2=save(ratings=scores([2,2,2,2,2]),id=d["id"],notes="Improved")
check("updating the draft keeps one record", d2["id"]==d["id"] and d2["percent"]==100 and len(M.list_scorecards(rid,ra))==1)
check("drafts do not count as interviews on the dashboard", M.stats()["interviews"]==0)
check("only the interviewer or an admin can edit a draft", raises(lambda: save(req=RC2,ratings=scores([1,1,1]),id=d["id"]),403) and save(req=AD,ratings=scores([2,2,2]),id=d["id"])["id"]==d["id"])

print("== finalise ==")
check("needs at least 3 rated questions", raises(lambda: save(final=True,ratings=scores([2,2]),id=d["id"]),400))
fin=save(final=True,ratings=scores([2,2,1,2,2,1]),id=d["id"])
check("final scorecard: 83% advance", fin["status"]=="final" and fin["percent"]==83 and fin["recommendation"]=="advance")
check("a final scorecard is locked", raises(lambda: save(ratings=scores([0,0,0]),id=d["id"]),400))
rows=M.list_submissions(requirement_id=rid)
check("the profile now shows in the Review inbox", any(x["resume_id"]==ra for x in rows))
mid=[x for x in rows if x["resume_id"]==ra][0]["id"]
cm=[c for c in M.list_comments(mid) if "Interview scorecard" in c["body"]]
check("an internal comment records the result", len(cm)==1 and cm[0]["visibility"]=="internal" and "83%" in cm[0]["body"] and "round 1" in cm[0]["body"])
check("the vendor-visible side never sees it", all(c["visibility"]=="internal" for c in cm))
check("dashboard now counts 1 interview", M.stats()["interviews"]==1)
r2=save(round=2,final=True,ratings=scores([0,1,0,1]))
check("a second round is a separate scorecard, 25% reject", r2["id"]!=d["id"] and r2["percent"]==25 and r2["recommendation"]=="reject")
lst=M.list_scorecards(rid,ra); check("list shows both rounds, newest round first", [x["round"] for x in lst]==[2,1] and lst[0]["candidate"]=="Asha" and lst[0]["req_id"]=="R-1")
check("list rows are light (no guide)", all("guide_json" not in x and "guide" not in x for x in lst))
check("dashboard counts both", M.stats()["interviews"]==2)
check("recommendation bands (75 / 50)", M._scorecard_numbers(scores([2,2,2,1]))[4]=="advance" and M._scorecard_numbers(scores([2,1,1,1]))[4]=="hold" and M._scorecard_numbers(scores([1,1,1,0]))[4]=="reject" and M._scorecard_numbers(scores([2,2]))[4]=="")

print("== validation ==")
check("score must be 0, 1 or 2", raises(lambda: save(ratings={qids[0]:{"score":3,"note":""}}),400) and raises(lambda: save(ratings={qids[0]:{"score":True,"note":""}}),400))
check("question must belong to the guide", raises(lambda: save(ratings={"q999":{"score":1,"note":""}}),400))
check("note and overall-notes length limits", raises(lambda: save(ratings={qids[0]:{"score":1,"note":"x"*501}}),400) and raises(lambda: save(notes="x"*3001),400))
check("round must be 1-20", raises(lambda: save(round=0),400) and raises(lambda: save(round=21),400))
check("guide must be a real guide", raises(lambda: save(guide={"nope":1}),400))
check("unknown candidate or requirement -> 404", raises(lambda: save(resume_id=99999),404) and raises(lambda: save(requirement_id=99999),404))
check("cannot attach a scorecard id to another candidate", raises(lambda: save(resume_id=rb,id=r2["id"],ratings=scores([1,1,1])),400))
check("unknown scorecard -> 404", raises(lambda: M.get_scorecard(99999),404))

print("== access ==")
check("recruiter and admin can use it", all(R(p,tok[r]) for r in ("recruiter","admin") for p in ("/api/interview/scorecards","/api/interview/scorecards/1")))
check("vendors are blocked (403)", raises(lambda: R("/api/interview/scorecards",tok["vendor"]),403) and raises(lambda: R("/api/interview/scorecards/1",tok["vendor"]),403))
check("audit trail records draft and final", {"interview.scorecard_draft","interview.scorecard_final"}<= {a["action"] for a in M.admin_audit(limit=200)})

print("== cleanup ==")
M.bulk_delete_resumes({"ids":[ra]},RC); check("deleting the candidate removes their scorecards", M.list_scorecards(rid,ra)==[] and M.stats()["interviews"]==0)
print(); print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
