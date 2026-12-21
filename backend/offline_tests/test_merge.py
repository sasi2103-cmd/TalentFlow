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
class F:
    def __init__(s,n,d): s.filename=n; s._d=d.encode()
    async def read(s): return s._d
tok={}
for role,email,pw in (("admin","admin@talentflow.local","Admin@123"),("recruiter","recruiter@talentflow.local","Recruiter@123"),("vendor","vendor@talentflow.local","Vendor@123")):
    tok[role]=M.login(M.LoginIn(email=email,password=pw))["token"]
M.AUTH_ENABLED=True
AD,RC,V=R("/api/admin/x",tok["admin"]),R("/api/submissions",tok["recruiter"]),R("/api/portal/x",tok["vendor"])
def add_req(**k):
    base=dict(title="Role",skills="",customer="",req_id="",status="Open"); base.update(k)
    with M.db() as c:
        cols=",".join(base); c.execute(f"INSERT INTO requirements ({cols}) VALUES ({','.join('?' for _ in base)})",list(base.values()))
        return c.execute("SELECT last_insert_rowid()").fetchone()[0]
def staff_upload(r,*files): return asyncio.run(M.upload_resumes(r,[F(*f) for f in files]))
def vendor_upload(r,*files): return asyncio.run(M.portal_upload_profiles(r,[F(*f) for f in files]))

print("== 1. strong match = all mandatory skills AND score >= 65 ==")
check("rule", M.is_strong({"score":65,"must_have_pass":True}) and not M.is_strong({"score":64.9,"must_have_pass":True}) and not M.is_strong({"score":95,"must_have_pass":False}) and M.is_strong({"score":70}))
check("saved rows use the same rule", M._stored_strong({"score":80,"match_details":json.dumps({"must_have_pass":True})}) and not M._stored_strong({"score":80,"match_details":json.dumps({"must_have_pass":False})}) and M._stored_strong({"score":80,"match_details":""}) and not M._stored_strong({"score":60,"match_details":""}))
req=add_req(title="Embedded Engineer",skills="Embedded C, CAN, RTOS",customer="Bosch",req_id="B-1",experience_years=3,location="Pune",description="Embedded firmware for automotive ECUs in Pune")
staff_upload(RC,("full.txt","Name: Full Match\nEmail: full@x.com\nPhone: 98765 43210\nExp: 5\nEmbedded C, CAN and RTOS firmware for automotive ECUs, Pune"),
                ("part.txt","Name: Partial\nEmail: part@x.com\nExp: 5\nEmbedded C only. Automotive ECUs firmware in Pune"))
fit=M.requirement_fit(req)["results"]; by={x["name"]:x for x in fit}
check("fit results carry the strong flag and mandatory result", by["Full Match"]["strong"] is True and by["Full Match"]["must_have_pass"] is True and by["Partial"]["strong"] is False and by["Partial"]["must_have_pass"] is False)
rid=[r["id"] for r in M.list_resumes() if r["name"]=="Full Match"][0]
check("resume_fit has it too", [x for x in M.resume_fit(rid)["results"] if x["requirement_id"]==req][0]["strong"] is True)
M.run_matching(req); ms=M.match_summary(req); check("saved-match summary: 1 strong of 2", ms["strong_matches"]==1 and ms["total"]==2)

print("== 2. summary is cached and never stale ==")
M.admin_audit()  # warm
first=M.overall_summary(refresh=1); second=M.overall_summary()
check("second call is served from the cache", first["cached"] is False and second["cached"] is True)
check("summary uses the new rule", second["totals"]["strong_pairs"]==1 and second["thresholds"]["needs_all_mandatory"] is True)
M.audit({"id":1,"name":"x","role":"admin"},"test.audit","noise"); M.login(M.LoginIn(email="recruiter@talentflow.local",password="Recruiter@123"))
check("audit lines and sign-ins do NOT invalidate it", M.overall_summary()["cached"] is True)
add_req(title="Another role",skills="Python",customer="Hitachi",req_id="H-1")
check("a new requirement DOES invalidate it", M.overall_summary()["cached"] is False and M.overall_summary()["cached"] is True)
staff_upload(RC,("x.txt","Name: Xavier\nEmail: xav@x.com\nExp: 1\nPython"))
check("a new resume invalidates it", M.overall_summary()["cached"] is False)
M.update_match(M.list_matches(req)[0]["id"],M.MatchUpdate(status="screening"),RC)
check("a status change invalidates it", M.overall_summary()["cached"] is False)
check("refresh=1 always recalculates", M.overall_summary(refresh=1)["cached"] is False)

print("== 3. revisions: older revision is superseded ==")
old_id=add_req(title="Cloud Architect",skills="AWS",customer="Hitachi",req_id="SOW-77",status="Open")
check("open requirement visible to vendors", any(r["id"]==old_id for r in M.portal_requirements(V)))
new=M.save_reviewed_requirement(M.ReviewedRequirementSave(requirement=M.Requirement(title="Cloud Architect v2",skills="AWS, Terraform",customer="Hitachi",req_id="SOW-77",status="Open"),decision="revision",existing_id=old_id),RC)
check("revision saved with number 2", new["action"]=="revision_saved" and new["revision_number"]==2)
with M.db() as c: st={r["id"]:r["status"] for r in c.execute("SELECT id,status FROM requirements WHERE id IN (?,?)",(old_id,new["id"]))}
check("old revision marked Superseded, new one stays open", st[old_id]=="Superseded" and st[new["id"]]=="Open")
pv=[r["id"] for r in M.portal_requirements(V)]; check("vendors no longer see the superseded one", old_id not in pv and new["id"] in pv)
check("summary ignores it", all(r["id"]!=old_id for r in M.overall_summary(refresh=1)["requirements"]))
vpid=None
vendor_upload(V,("v1.txt","Name: Vee One\nEmail: vee1@v.com\nExp: 4\nAWS Terraform"))
vpid=M.portal_profiles(V)[0]["id"]
check("vendor cannot submit to a superseded requirement", raises(lambda: M.portal_submit(M.SubmitIn(requirement_id=old_id,resume_ids=[vpid]),V),400))
r3=M.save_reviewed_requirement(M.ReviewedRequirementSave(requirement=M.Requirement(title="Cloud Architect v3",skills="AWS",customer="Hitachi",req_id="SOW-77",status="Open"),decision="revision",existing_id=new["id"]),RC)
with M.db() as c: st={r["id"]:r["status"] for r in c.execute("SELECT id,status FROM requirements WHERE id IN (?,?,?)",(old_id,new["id"],r3["id"]))}
check("third revision supersedes the whole chain", st[old_id]=="Superseded" and st[new["id"]]=="Superseded" and st[r3["id"]]=="Open")
check("duplicate without a decision is still refused (409)", raises(lambda: M.save_reviewed_requirement(M.ReviewedRequirementSave(requirement=M.Requirement(title="T",req_id="SOW-77",customer="Hitachi"),decision="create"),RC),409))

print("== 4. Excel/CSV import uses Req ID + customer ==")
def csv_up(text): return asyncio.run(M.upload_requirements(F("r.csv",text)))
r=csv_up("Req ID,Customer,Job Title,Essential Skills,Location\nSOW-9,Bosch,Role A,Java,Pune\nSOW-9,Hitachi,Role B,Java,Pune\nSOW-9,Bosch,Role A again,Java,Pune\n")
check("same ID for two customers: both added; same customer: skipped", r["added"]==2 and len(r["errors"])==1 and "already exists" in r["errors"][0])
r=csv_up("Req ID,Customer,Job Title,Essential Skills,Location\nsow-9,BOSCH,Role A,Java,Pune\n"); check("case and spacing do not hide a duplicate", r["added"]==0)

print("== 5. one duplicate rule for staff and vendors ==")
r=staff_upload(RC,("full_copy.txt","Name: Full Match\nEmail: full@x.com\nPhone: 98765 43210\nExp: 5\nEmbedded C, CAN and RTOS firmware for automotive ECUs, Pune"))
check("staff upload: duplicate skipped with a reason", r["added"]==0 and len(r["skipped"])==1)
r=staff_upload(RC,("a.txt","Name: Other\nEmail: other@x.com\nPhone: +91 98765-43210\nExp: 2\nSomething else"))
check("staff upload: same phone in a different format is caught", r["added"]==0 and r["skipped"][0]["reason"]=="same phone number")
r=vendor_upload(V,("copy.txt","Name: Full Match\nEmail: full@x.com\nPhone: 98765 43210\nExp: 5\nEmbedded C, CAN and RTOS firmware for automotive ECUs, Pune"))
check("vendor cannot add a profile that staff already hold", r["added"]==0 and "already registered" in r["errors"][0])
check("...and the message does not name anyone", "Full Match" not in r["errors"][0] and "full@x.com" not in r["errors"][0])
r=vendor_upload(V,("v1_again.txt","Name: Vee One\nEmail: vee1@v.com\nExp: 4\nAWS Terraform")); check("vendor re-upload of own profile is explained", r["added"]==0 and "you already uploaded" in r["errors"][0])
r=vendor_upload(V,("v1_new.txt","Name: Vee Different File\nEmail: VEE1@v.com\nExp: 4\nother text")); check("same email, different file, is still a duplicate", r["added"]==0)
r=vendor_upload(V,("v2.txt","Name: Vee Two\nEmail: vee2@v.com\nPhone: 90000 11111\nExp: 3\nPython")); check("a genuinely new profile is accepted", r["added"]==1)
with M.db() as c: check("vendor upload stores the file hash", all(x[0] for x in c.execute("SELECT resume_hash FROM resumes WHERE owner_vendor_id IS NOT NULL")))
check("empty vendor file rejected", "empty" in vendor_upload(V,("e.txt",""))["errors"][0])

print("== 6. vendors never see customer names ==")
add_req(title="Supply Chain Planner (ESAB)",skills="MRP",customer="ESAB",req_id="E-1",description="ESAB is a global provider. Work with Saint Gobain teams and esab suppliers.",responsibilities="Plan for ESAB sites",deliverables="Weekly report to Saint-Gobain")
add_req(title="Glass Engineer",skills="Float",customer="Saint-Gobain",req_id="S-1",description="Saint-Gobain float line",project_domain="Glass at Saint-Gobain")
pr={r["req_id"]:r for r in M.portal_requirements(V)}
blob=json.dumps(pr["E-1"])+json.dumps(pr["S-1"])
check("title suffix removed", pr["E-1"]["title"]=="Supply Chain Planner")
check("no customer name anywhere in what vendors receive (any spelling)", not any(n in blob.lower() for n in ("esab","saint-gobain","saint gobain")))
check("meaning preserved", "the customer is a global provider" in pr["E-1"]["description"])
check("no customer field or hiring manager", all("customer" not in r and "hiring_manager" not in r and "source_document" not in r for r in pr.values()))
check("SOW details are shown to vendors", all(k in pr["E-1"] for k in ("project_domain","duration_months","grade","deliverables","responsibilities","education_experience_requirements")))
check("staff still see the real customer", any(x["customer"]=="ESAB" for x in M.list_requirements()))

print("== 7. matches page data and vendor submissions ==")
open_req=[r for r in M.portal_requirements(V) if r["req_id"]=="B-1"][0]["id"]
vp=[p["id"] for p in M.portal_profiles(V) if p["name"]=="Vee Two"][0]
M.portal_submit(M.SubmitIn(requirement_id=open_req,resume_ids=[vp]),V)
row=[m for m in M.list_matches(open_req) if m["vendor_id"]][0]
check("list_matches shows source, vendor, comments and feedback", row["source"]=="vendor" and row["vendor_name"]=="Demo Vendor" and row["comment_count"]==0 and "feedback" in row)
check("vendor submission keeps its explanation (match_details)", "must_have_pass" in row["match_details"])
M.add_comment(row["id"],M.CommentIn(body="Looks fine",visibility="vendor"),RC)
check("comment count updates", [m for m in M.list_matches(open_req) if m["id"]==row["id"]][0]["comment_count"]==1)

print("== 8. delete rules ==")
check("recruiter cannot delete everything", raises(lambda: M.bulk_delete_requirements({"delete_all":True},RC),403) and raises(lambda: M.bulk_delete_resumes({"delete_all":True},RC),403))
check("recruiter can still delete selected ones", M.bulk_delete_requirements({"ids":[add_req(title="Temp",skills="x")]},RC)["deleted"]==1)
res=M.bulk_delete_requirements({"ids":[open_req]},RC)
check("response warns that vendor submissions went with it", res["vendor_submissions_removed"]==1)
vp2=[p["id"] for p in M.portal_profiles(V) if p["name"]=="Vee One"][0]
M.portal_submit(M.SubmitIn(requirement_id=r3["id"],resume_ids=[vp2]),V)
res=M.bulk_delete_resumes({"ids":[vp2]},RC); check("same warning when deleting a profile", res["vendor_submissions_removed"]==1)
au=M.admin_audit(limit=500); acts=[a["action"] for a in au]
check("every one of those actions is in the audit trail", all(x in acts for x in ("requirement.revision_saved","resume.upload","requirement.bulk_delete","resume.bulk_delete","vendor.upload")))
check("audit says who and how many", any("vendor submission(s) removed" in a["detail"] and a["user_name"]=="Recruiter User" for a in au))
res=M.bulk_delete_resumes({"delete_all":True},AD); check("admin can delete all, and it is logged", res["deleted"]>0 and any(a["action"]=="resume.bulk_delete" and "(all)" in a["detail"] and a["user_name"]=="Admin User" for a in M.admin_audit(limit=50)))
print(); print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
