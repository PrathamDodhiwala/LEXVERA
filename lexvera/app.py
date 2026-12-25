from __future__ import annotations
import hashlib,json,re,secrets,sqlite3,tempfile,time
from pathlib import Path
from fastapi import FastAPI,Request,HTTPException,Depends,UploadFile,File,Form
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from .db import ROOT,RUNTIME,connect,init,authenticate,session_create,session_user
from .ingest import ingest
from .research import answer,index,settings,make_index
from .evaluate import run

app=FastAPI(title="LEXVERA",version="0.1.0")
init()
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
attempts={}
@app.middleware("http")
async def protection(request,call_next):
    if request.method not in {"GET","HEAD","OPTIONS"}:
        origin=request.headers.get("origin")
        if origin and origin!=str(request.base_url).rstrip("/"):
            return JSONResponse({"detail":"Cross-origin action blocked."},403)
        if request.headers.get("x-lexvera")!="1":
            return JSONResponse({"detail":"Missing request validation header."},403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Cache-Control"]="no-store"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return response

def user(request:Request):
    u=session_user(request.cookies.get("lexvera_session"))
    if not u:raise HTTPException(401,"Sign in first.")
    return u

class Login(BaseModel):
    username:str=Field(min_length=1,max_length=64)
    password:str=Field(min_length=1,max_length=256)
class Thread(BaseModel):
    title:str=Field(min_length=1,max_length=100)
class Question(BaseModel):
    question:str=Field(min_length=3,max_length=1500)
    thread_id:int
    demo:bool=False
class Pin(BaseModel):
    section_id:int
    pinned:bool=True

@app.get("/")
def home():return FileResponse(ROOT/"static/index.html")
@app.get("/api/health")
def health():return {"status":"ok","version":"0.1.0"}
@app.post("/api/login")
def login(body:Login,request:Request):
    ip=request.client.host if request.client else "local"
    recent=[t for t in attempts.get(ip,[]) if time.time()-t<300]
    if len(recent)>=8:raise HTTPException(429,"Too many attempts. Try again in five minutes.")
    uid=authenticate(body.username,body.password)
    if uid is None:attempts[ip]=recent+[time.time()];raise HTTPException(401,"Invalid username or password.")
    attempts.pop(ip,None)
    token=session_create(uid); res=JSONResponse({"username":body.username})
    res.set_cookie("lexvera_session",token,httponly=True,samesite="strict",secure=request.url.scheme=="https",max_age=28800)
    return res
@app.post("/api/logout")
def logout(request:Request,u=Depends(user)):
    with connect() as con: con.execute("DELETE FROM sessions WHERE token_hash=?",(hashlib.sha256(request.cookies["lexvera_session"].encode()).hexdigest(),))
    res=JSONResponse({"ok":True});res.delete_cookie("lexvera_session");return res
@app.get("/api/me")
def me(u=Depends(user)):return u

def owned(con,tid,uid):
    row=con.execute("SELECT * FROM threads WHERE id=? AND user_id=?",(tid,uid)).fetchone()
    if not row:raise HTTPException(404,"Research thread not found.")
    return row
@app.get("/api/dashboard")
def dashboard(u=Depends(user)):
    with connect() as con:
        docs=[dict(d) for d in con.execute("SELECT d.id,doc_key,title,kind,edition,url,sha256,demo,COUNT(s.id) count FROM documents d LEFT JOIN sections s ON d.id=s.document_id GROUP BY d.id ORDER BY d.demo,d.title")]
        threads=[dict(t) for t in con.execute("SELECT t.*,COUNT(a.id) count FROM threads t LEFT JOIN answers a ON t.id=a.thread_id WHERE t.user_id=? GROUP BY t.id ORDER BY t.id DESC",(u["id"],))]
        log=dict(con.execute("SELECT COUNT(*) requests,ROUND(AVG(latency_ms)) avg_ms FROM usage WHERE user_id=?",(u["id"],)).fetchone())
    conf=settings()
    return {"documents":docs,"threads":threads,"usage":log,"provider":conf["provider"],"model":conf["model"] if conf["provider"]!="extractive" else "Exact-source readout","embedding":"SentenceTransformer (configured)" if conf.get("embedding_model") else "Local LSA + BM25","required_sources":json.loads((ROOT/"data/sources.json").read_text())}
@app.post("/api/threads")
def create_thread(body:Thread,u=Depends(user)):
    title=body.title.strip()
    if not title:raise HTTPException(422,"Enter a matter name.")
    with connect() as con:tid=con.execute("INSERT INTO threads(user_id,title) VALUES(?,?)",(u["id"],title)).lastrowid
    return {"id":tid,"title":title}
@app.get("/api/threads/{tid}")
def thread(tid:int,u=Depends(user)):
    with connect() as con:
        t=dict(owned(con,tid,u["id"]))
        t["answers"]=[{**dict(r),"result":json.loads(r["result"])} for r in con.execute("SELECT * FROM answers WHERE thread_id=? ORDER BY id",(tid,))]
        t["pins"]=[dict(r) for r in con.execute("SELECT s.id,s.number,s.heading,d.title,d.doc_key,d.kind,d.demo FROM pins p JOIN sections s ON p.section_id=s.id JOIN documents d ON d.id=s.document_id WHERE p.thread_id=?",(tid,))]
    return t
@app.post("/api/ask")
def ask(body:Question,u=Depends(user)):
    q=body.question.strip()
    if len(q)<3:raise HTTPException(422,"Enter a research question.")
    with connect() as con:owned(con,body.thread_id,u["id"])
    try:result=answer(q,body.demo)
    except Exception as exc:raise HTTPException(503,"Research index unavailable: "+type(exc).__name__)
    with connect() as con:
        con.execute("INSERT INTO answers(thread_id,question,result) VALUES(?,?,?)",(body.thread_id,q,json.dumps(result)))
        con.execute("INSERT INTO usage(user_id,mode,status,latency_ms) VALUES(?,?,?,?)",(u["id"],result["mode"],result["status"],result["latency_ms"]))
    return result
@app.post("/api/threads/{tid}/pin")
def pin(tid:int,body:Pin,u=Depends(user)):
    with connect() as con:
        owned(con,tid,u["id"])
        if not con.execute("SELECT 1 FROM sections WHERE id=?",(body.section_id,)).fetchone():raise HTTPException(404,"Section not found.")
        if body.pinned:con.execute("INSERT OR IGNORE INTO pins VALUES(?,?)",(tid,body.section_id))
        else:con.execute("DELETE FROM pins WHERE thread_id=? AND section_id=?",(tid,body.section_id))
    return {"ok":True}
@app.get("/api/library/{did}")
def library(did:int,u=Depends(user)):
    with connect() as con:
        row=con.execute("SELECT id,doc_key,title,kind,edition,url,sha256,demo FROM documents WHERE id=?",(did,)).fetchone()
        if not row:raise HTTPException(404,"Document not found.")
        return {**dict(row),"sections":[dict(r) for r in con.execute("SELECT id,number,heading,page_start,page_end FROM sections WHERE document_id=? ORDER BY id",(did,))]}
@app.get("/api/sections/{sid}")
def section(sid:int,u=Depends(user)):
    with connect() as con:
        r=con.execute("SELECT s.*,d.title,d.doc_key,d.kind,d.edition,d.url,d.demo FROM sections s JOIN documents d ON d.id=s.document_id WHERE s.id=?",(sid,)).fetchone()
    if not r:raise HTTPException(404,"Section not found.")
    return dict(r)
@app.get("/api/original/{did}")
def original(did:int,u=Depends(user)):
    with connect() as con:r=con.execute("SELECT original FROM documents WHERE id=?",(did,)).fetchone()
    if not r:raise HTTPException(404,"Document not found.")
    path=Path(r["original"])
    if path.suffix.lower()==".pdf":return FileResponse(path,media_type="application/pdf")
    return FileResponse(path,media_type="application/octet-stream",filename="original.html")
@app.post("/api/upload")
async def upload(file:UploadFile=File(...),title:str=Form(...),doc_key:str=Form(...),kind:str=Form(...),edition:str=Form(...),url:str=Form(""),start_page:int=Form(1),u=Depends(user)):
    if not re.fullmatch(r"[A-Z][A-Z0-9_-]{1,30}",doc_key) or kind not in {"section","rule"} or not 1<=start_page<=500 or not title.strip() or not edition.strip() or len(title)>200 or len(edition)>200 or (url and not re.fullmatch(r"https://[^\s]{1,1000}",url)):
        raise HTTPException(422,"Check document key, title, edition, URL and page number.")
    suffix=Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf",".html",".htm"}:raise HTTPException(422,"Only PDF and HTML accepted.")
    data=await file.read(30*1024*1024+1)
    if len(data)>30*1024*1024:raise HTTPException(413,"File exceeds 30 MB.")
    if suffix==".pdf" and not data.startswith(b"%PDF-"):raise HTTPException(422,"Invalid PDF signature.")
    try:
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/("upload"+suffix);p.write_bytes(data)
            result=ingest(p,{"key":doc_key,"title":title,"kind":kind,"edition":edition,"url":url,"start_page":start_page})
        make_index.cache_clear()
        return result
    except Exception as exc:raise HTTPException(422,str(exc)[:300])
@app.post("/api/evaluation")
def evaluation(demo:bool=False,u=Depends(user)):
    try:return run(demo)
    except Exception as exc:raise HTTPException(503,"Evaluation unavailable: "+type(exc).__name__)
@app.get("/api/logs")
def logs(u=Depends(user)):
    with connect() as con:return [dict(r) for r in con.execute("SELECT mode,status,latency_ms,created FROM usage WHERE user_id=? ORDER BY id DESC LIMIT 100",(u["id"],))]
