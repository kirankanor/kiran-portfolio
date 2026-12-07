import os, sqlite3, secrets, shutil
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Header
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")
STORAGE_DIR = Path(os.getenv("PORTFOLIO_STORAGE_DIR", str(BASE / "storage"))).resolve()
DB = STORAGE_DIR / "portfolio.db"
UPLOADS = STORAGE_DIR / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
DB.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Portfolio CMS", version="1.0.0")
app.mount("/uploads", StaticFiles(directory=UPLOADS), name="uploads")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, tagline TEXT DEFAULT '', description TEXT DEFAULT '',
            category TEXT DEFAULT 'Other', technologies TEXT DEFAULT '',
            live_url TEXT DEFAULT '', github_url TEXT DEFAULT '', demo_api_url TEXT DEFAULT '',
            cover_image TEXT DEFAULT '', display_order INTEGER DEFAULT 0,
            status TEXT DEFAULT 'published', featured INTEGER DEFAULT 0
        )""")
        count = con.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        if count == 0:
            con.execute("""INSERT INTO projects
            (title,tagline,description,category,technologies,github_url,demo_api_url,display_order,status,featured)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", (
                "Internal Knowledge Assistant",
                "Ask questions across internal documents with grounded answers and citations.",
                "A RAG-powered document chatbot. The original uploaded frontend used Streamlit and sent POST /chat requests to a FastAPI backend. This portfolio version provides a browser-based demo shell. Add your backend URL in the admin dashboard when it is ready.",
                "AI / RAG", "Python, FastAPI, RAG, PostgreSQL, pgvector",
                "", "", 1, "published", 1
            ))

init_db()

def admin_auth(x_admin_token: Optional[str] = Header(default=None)):
    token = os.getenv("ADMIN_TOKEN", "change-this-token")
    if not x_admin_token or not secrets.compare_digest(x_admin_token, token):
        raise HTTPException(status_code=401, detail="Invalid admin token")
    return True

class ProjectIn(BaseModel):
    title: str
    tagline: str = ""
    description: str = ""
    category: str = "Other"
    technologies: str = ""
    live_url: str = ""
    github_url: str = ""
    demo_api_url: str = ""
    display_order: int = 0
    status: str = "published"
    featured: bool = False

def serialize(row):
    d = dict(row)
    d["technologies"] = [x.strip() for x in (d.get("technologies") or "").split(",") if x.strip()]
    d["featured"] = bool(d.get("featured"))
    return d

@app.get("/api/projects")
def list_projects(all: bool = False, x_admin_token: Optional[str] = Header(default=None)):
    if all:
        expected = os.getenv("ADMIN_TOKEN", "change-this-token")
        if not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
            raise HTTPException(status_code=401, detail="Invalid admin token")
    with db() as con:
        if all:
            rows = con.execute("SELECT * FROM projects ORDER BY display_order,id").fetchall()
        else:
            rows = con.execute("SELECT * FROM projects WHERE status='published' ORDER BY display_order,id").fetchall()
    return [serialize(r) for r in rows]

@app.post("/api/projects", dependencies=[Depends(admin_auth)])
def create_project(p: ProjectIn):
    with db() as con:
        cur = con.execute("""INSERT INTO projects
        (title,tagline,description,category,technologies,live_url,github_url,demo_api_url,display_order,status,featured)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (p.title,p.tagline,p.description,p.category,p.technologies,p.live_url,p.github_url,p.demo_api_url,p.display_order,p.status,int(p.featured)))
        row = con.execute("SELECT * FROM projects WHERE id=?", (cur.lastrowid,)).fetchone()
    return serialize(row)

@app.put("/api/projects/{project_id}", dependencies=[Depends(admin_auth)])
def update_project(project_id: int, p: ProjectIn):
    with db() as con:
        cur = con.execute("""UPDATE projects SET title=?,tagline=?,description=?,category=?,technologies=?,
        live_url=?,github_url=?,demo_api_url=?,display_order=?,status=?,featured=? WHERE id=?""",
        (p.title,p.tagline,p.description,p.category,p.technologies,p.live_url,p.github_url,p.demo_api_url,p.display_order,p.status,int(p.featured),project_id))
        if not cur.rowcount: raise HTTPException(404, "Project not found")
        row = con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    return serialize(row)

@app.delete("/api/projects/{project_id}", dependencies=[Depends(admin_auth)])
def delete_project(project_id: int):
    with db() as con:
        cur = con.execute("DELETE FROM projects WHERE id=?", (project_id,))
        if not cur.rowcount: raise HTTPException(404, "Project not found")
    return {"deleted": True}

@app.post("/api/upload", dependencies=[Depends(admin_auth)])
async def upload_image(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".png",".jpg",".jpeg",".webp",".gif"}:
        raise HTTPException(400, "Use PNG, JPG, WEBP or GIF")
    name = secrets.token_hex(12) + suffix
    target = UPLOADS / name
    with target.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    return {"url": f"/uploads/{name}"}

@app.post("/api/demo-chat")
async def demo_chat(payload: dict):
    # Proxy is intentionally configured per project; no API key is exposed to the browser.
    question = (payload.get("question") or "").strip()
    project_id = payload.get("project_id")
    if not question: raise HTTPException(400, "Question is required")
    with db() as con:
        row = con.execute("SELECT demo_api_url FROM projects WHERE id=?", (project_id,)).fetchone()
    if not row or not row["demo_api_url"]:
        raise HTTPException(503, "Demo backend is not configured yet. Add the FastAPI /chat URL in Admin.")
    import httpx
    url = row["demo_api_url"].rstrip("/")
    if not url.endswith("/chat"): url += "/chat"
    try:
        async with httpx.AsyncClient(timeout=240) as client:
            response = await client.post(url, json={"question": question, "top_k": 5})
            response.raise_for_status()
            data = response.json()
    except Exception as exc:
        raise HTTPException(502, f"Demo backend request failed: {exc}")
    if not isinstance(data, dict) or "answer" not in data:
        raise HTTPException(502, "Backend must return JSON containing an 'answer' field")
    return data

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/")
def home():
    return FileResponse(BASE / "static" / "index.html")

@app.get("/admin")
def admin():
    return FileResponse(BASE / "static" / "admin.html")
