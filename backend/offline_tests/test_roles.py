import sys, types, time, sqlite3, asyncio, importlib.util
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
    def __init__(s,code,detail=""): s.status_code=code; s.detail=detail; super().__init__(detail)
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
    return {"filename":name,"name":g("name"),"email":g("email"),"phone":"","experience_years":int(g("exp") or 0),"text":text}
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
    r=NS(method="GET", url=NS(path=path), headers={"authorization":f"Bearer {token}"} if token else {}, state=NS(user=None))
    M.enforce_auth(r); return r
class F:
    def __init__(s,n,d): s.filename=n; s._d=d.encode()
    async def read(s): return s._d
def upload(r, *files): return asyncio.run(M.portal_upload_profiles(r,[F(*f) for f in files]))

print("== migration from the old database ==")
with M.db() as c:
    mc={x["name"] for x in c.execute("PRAGMA table_info(matches)")}; rc={x["name"] for x in c.execute("PRAGMA table_info(resumes)")}
    old=c.execute("SELECT source, status, vendor_id FROM matches WHERE id=1").fetchone()
check("matches got the new columns", {"source","vendor_id","submitted_by","submitted_at","updated_at","feedback"}<=mc)
check("resumes got owner columns", {"owner_vendor_id","uploaded_by"}<=rc)
check("old row kept its data, source defaults to recruiter", old["status"]=="shortlisted" and old["source"]=="recruiter" and old["vendor_id"] is None)

# data
with M.db() as c:
    c.execute("INSERT INTO requirements (customer,title,skills,experience_years,location,openings,req_id,status,description,max_experience_years,hiring_manager) VALUES ('Bosch','Embedded Engineer','Embedded C, CAN, RTOS',3,'Pune',2,'REQ-1','Open','Write firmware.',6,'Secret Manager')")
    c.execute("INSERT INTO requirements (customer,title,skills,experience_years,location,openings,req_id,status) VALUES ('Hitachi','Cloud Architect','AWS, Terraform',5,'Chennai',1,'REQ-2','On Hold')")
    c.execute("INSERT INTO requirements (customer,title,skills,experience_years,location,openings,req_id,status) VALUES ('ESAB','Welding Engineer','WPS/PQR',2,'Pune',1,'REQ-3','Urgent')")
    ids={r["req_id"]:r["id"] for r in c.execute("SELECT id, req_id FROM requirements WHERE req_id != ''")}
tok={}
for role,email,pw in (("admin","admin@talentflow.local","Admin@123"),("recruiter","recruiter@talentflow.local","Recruiter@123"),("vendor","vendor@talentflow.local","Vendor@123"),("candidate","candidate@talentflow.local","Candidate@123")):
    tok[role]=M.login(M.LoginIn(email=email,password=pw))["token"]
M.AUTH_ENABLED=True
acme=M.admin_create_vendor(M.VendorCreate(name="Acme Staffing"))["id"]
M.admin_create_user(M.UserCreate(name="Acme User",email="acme@x.com",password="Acme1234",role="vendor",vendor_id=acme))
tok["acme"]=M.login(M.LoginIn(email="acme@x.com",password="Acme1234"))["token"]
V,RC,AD,AC=R("/api/portal/x",tok["vendor"]),R("/api/submissions",tok["recruiter"]),R("/api/admin/x",tok["admin"]),R("/api/portal/x",tok["acme"])

print("== vendor: requirements are read-only and limited ==")
reqs=M.portal_requirements(V); by={r["req_id"]:r for r in reqs}
check("vendor sees requirements incl. description", len(reqs)>=3 and by["REQ-1"]["description"]=="Write firmware.")
check("customer and hiring manager are hidden", all("customer" not in r and "hiring_manager" not in r for r in reqs))
check("open flag: Open/Urgent yes, On Hold no", by["REQ-1"]["open"] and by["REQ-3"]["open"] and not by["REQ-2"]["open"])

print("== vendor: upload profiles ==")
r=upload(V,("asha.txt","Name: Asha\nEmail: asha@v.com\nExp: 5\nEmbedded C CAN RTOS"),("bala.txt","Name: Bala\nEmail: bala@v.com\nExp: 2\nJava"),("blank.txt","   "),("dup.txt","Name: Asha Again\nEmail: ASHA@v.com\nExp: 5\nx"))
check("2 uploaded, blank and duplicate email rejected", r["added"]==2 and len(r["errors"])==2 and any("already uploaded" in e for e in r["errors"]))
mine=M.portal_profiles(V); check("vendor lists own profiles", len(mine)==2)
check("other vendor sees none of them", M.portal_profiles(AC)==[])
pid={p["name"]:p["id"] for p in mine}
check("own profile text readable, other vendor gets 404", "Embedded C" in M.portal_profile(pid["Asha"],V)["text"] and raises(lambda: M.portal_profile(pid["Asha"],AC),404))
check("recruiters can see vendor profiles with the vendor name", any(x["vendor"]=="Demo Vendor" for x in M.list_resumes()))

print("== vendor: submit ==")
s=M.portal_submit(M.SubmitIn(requirement_id=ids["REQ-1"],resume_ids=[pid["Asha"],pid["Bala"]]),V); check("2 profiles submitted to one requirement", s["added"]==2 and not s["skipped"])
s=M.portal_submit(M.SubmitIn(requirement_id=ids["REQ-1"],resume_ids=[pid["Asha"]]),V); check("duplicate submission skipped", s["added"]==0 and "already submitted" in s["skipped"][0])
check("On Hold requirement refuses submissions", raises(lambda: M.portal_submit(M.SubmitIn(requirement_id=ids["REQ-2"],resume_ids=[pid["Asha"]]),V),400))
s=M.portal_submit(M.SubmitIn(requirement_id=ids["REQ-3"],resume_ids=[pid["Asha"],99999]),V); check("one profile can go to several requirements; unknown id skipped", s["added"]==1 and len(s["skipped"])==1)
s=M.portal_submit(M.SubmitIn(requirement_id=ids["REQ-1"],resume_ids=[pid["Asha"]]),AC); check("another vendor cannot submit someone else's profile", s["added"]==0 and "not found" in s["skipped"][0])
check("empty selection -> 400", raises(lambda: M.portal_submit(M.SubmitIn(requirement_id=ids["REQ-1"],resume_ids=[]),V),400))
check("requirement list now shows what was submitted", set(M.portal_requirements(V)[[r["req_id"] for r in M.portal_requirements(V)].index("REQ-1")]["submitted_resume_ids"])=={pid["Asha"],pid["Bala"]})
check("submitted profile cannot be deleted", raises(lambda: M.portal_delete_profile(pid["Asha"],V),400))
upload(V,("cara.txt","Name: Cara\nEmail: cara@v.com\nExp: 1\nx")); cara=[p["id"] for p in M.portal_profiles(V) if p["name"]=="Cara"][0]
check("unsubmitted profile can be deleted", M.portal_delete_profile(cara,V)["deleted"]==cara)

print("== recruiter: review inbox, comments, status ==")
inbox=M.list_submissions(); mm={(x["candidate"],x["req_id"]):x for x in inbox}
check("inbox lists vendor submissions with vendor, score and requirement", len(inbox)>=3 and mm[("Asha","REQ-1")]["vendor_name"]=="Demo Vendor" and mm[("Asha","REQ-1")]["score"]>mm[("Bala","REQ-1")]["score"])
check("Asha is a strong match for REQ-1 (all 3 skills)", [x.lower() for x in mm[("Asha","REQ-1")]["matched_skills"]]==["embedded c","can","rtos"])
check("legacy shortlisted match still appears (status not pending)", any(x["candidate"]=="Old Candidate" for x in inbox))
mid=mm[("Asha","REQ-1")]["id"]
c1=M.add_comment(mid,M.CommentIn(body="Strong on CAN. Check notice period.",visibility="internal"),RC)
c2=M.add_comment(mid,M.CommentIn(body="Thanks, we will call her tomorrow.",visibility="vendor"),RC)
check("comments saved with author and role", [ (c["author_role"],c["visibility"]) for c in M.list_comments(mid)]==[("recruiter","internal"),("recruiter","vendor")])
check("empty / too long / bad visibility rejected", raises(lambda: M.add_comment(mid,M.CommentIn(body="  "),RC),400) and raises(lambda: M.add_comment(mid,M.CommentIn(body="x"*2001),RC),400) and raises(lambda: M.add_comment(mid,M.CommentIn(body="a",visibility="public"),RC),400))
check("comment on unknown profile -> 404", raises(lambda: M.add_comment(99999,M.CommentIn(body="a"),RC),404))
M.update_match(mid,M.MatchUpdate(status="shortlisted",feedback="Please send a notice period."),RC)
check("invalid status -> 400, unknown id -> 404", raises(lambda: M.update_match(mid,M.MatchUpdate(status="hired"),RC),400) and raises(lambda: M.update_match(99999,M.MatchUpdate(status="placed"),RC),404))
check("comment count shown in inbox", [x for x in M.list_submissions() if x["id"]==mid][0]["comment_count"]==2)
check("filter by vendor and status", all(x["vendor_id"] for x in M.list_submissions(vendor_id=1)) and [x["status"] for x in M.list_submissions(status="shortlisted")].count("shortlisted")>=2)
rid_old=M.open_for_review(M.ReviewCreate(requirement_id=ids["REQ-1"],resume_id=1),RC)
check("recruiter can open any profile for review", rid_old["created"] and not M.open_for_review(M.ReviewCreate(requirement_id=ids["REQ-1"],resume_id=1),RC)["created"])
check("vendor-visible comment refused on a non-vendor profile", raises(lambda: M.add_comment(rid_old["id"],M.CommentIn(body="hi",visibility="vendor"),RC),400))
M.run_matching(ids["REQ-3"])  # recruiter-run matches must not flood the inbox
check("plain run-matching rows stay out of the inbox", all(x["req_id"]!="REQ-3" or x["source"]!="recruiter" or x["status"]!="pending" for x in M.list_submissions()) and len(M.list_submissions(scope="all"))>len(M.list_submissions()))

print("== vendor sees only what is meant for them ==")
sub=M.portal_submissions(V); one=[i for i in sub["items"] if i["id"]==mid][0]
check("status and feedback visible", one["status"]=="shortlisted" and one["feedback"]=="Please send a notice period.")
check("only vendor-visible comments shown", [c["body"] for c in one["comments"]]==["Thanks, we will call her tomorrow."])
check("no score, customer or internal notes leak", all(k not in one for k in ("score","customer","notes","skill_score")))
check("summary counts by status", sub["summary"].get("shortlisted")==1 and sum(sub["summary"].values())==len(sub["items"]))
check("other vendor sees nothing", M.portal_submissions(AC)["items"]==[])
check("vendor cannot withdraw another vendor's submission", raises(lambda: M.portal_withdraw(mid,AC),404))
M.portal_withdraw(mid,V); check("vendor can withdraw", [i for i in M.portal_submissions(V)["items"] if i["id"]==mid][0]["status"]=="withdrawn")
check("withdrawn cannot be withdrawn again", raises(lambda: M.portal_withdraw(mid,V),400))
s=M.portal_submit(M.SubmitIn(requirement_id=ids["REQ-1"],resume_ids=[pid["Asha"]]),V); check("re-submitting a withdrawn profile works", s["added"]==1 and [i for i in M.portal_submissions(V)["items"] if i["id"]==mid][0]["status"]=="pending")
M.update_match(mid,M.MatchUpdate(status="placed"),RC); check("placed cannot be withdrawn", raises(lambda: M.portal_withdraw(mid,V),400))

print("== access control ==")
check("vendor token: portal ok, staff and admin blocked", all(R(p,tok["vendor"]) for p in ("/api/portal/requirements",)) and raises(lambda: R("/api/submissions",tok["vendor"]),403) and raises(lambda: R("/api/matches/1/comments",tok["vendor"]),403) and raises(lambda: R("/api/admin/audit",tok["vendor"]),403))
check("recruiter token: staff ok, portal and admin blocked", R("/api/submissions",tok["recruiter"]) and raises(lambda: R("/api/portal/requirements",tok["recruiter"]),403) and raises(lambda: R("/api/admin/vendor-report",tok["recruiter"]),403))
check("candidate cannot use vendor pages even though the URL is allowed", raises(lambda: M.portal_requirements(R("/api/portal/requirements",tok["candidate"])),403))
check("recruiter calling a vendor function directly is refused", raises(lambda: M.portal_submissions(RC),403))
M.AUTH_ENABLED=False; r=R("/api/portal/requirements",tok["vendor"]); check("auth OFF still recognises a signed-in vendor", r.state.user["role"]=="vendor")
r=R("/api/requirements"); check("auth OFF with no token = open preview", r.state.user["id"]==0); M.AUTH_ENABLED=True

print("== admin reports ==")
rep={x["name"]:x for x in M.admin_vendor_report()}; d=rep["Demo Vendor"]
check("vendor report counts", d["profiles"]==2 and d["submissions"]==3 and d["placed"]==1 and d["shortlisted"]>=1 and rep["Acme Staffing"]["submissions"]==0 and rep["Acme Staffing"]["shortlist_rate"]==0)
au=M.admin_audit(); acts={a["action"] for a in au}
check("audit trail records the key actions", {"login","vendor.upload","vendor.submit","comment.add","status.change","vendor.withdraw"}<=acts)
check("audit shows who did it", any(a["user_name"]=="Recruiter User" and a["action"]=="status.change" for a in au))
check("audit search works", all("withdraw" in (a["action"]+a["detail"]+a["user_name"]).lower() for a in M.admin_audit(q="withdraw")) and M.admin_audit(q="withdraw"))
print(); print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
