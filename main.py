import os
import random
import time
import json
from typing import Optional, List
import uuid
from fastapi import FastAPI, HTTPException, Request, Depends, Header, File, UploadFile, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

# Local Project Imports
from database import engine, SessionLocal, get_db
from models import Base, AnonymousUser, Complaint, ComplaintMessage, User
from security import generate_token, hash_token

# Rate Limiting
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.extension import _rate_limit_exceeded_handler
from slowapi.util import get_remote_address

# =========================
# INITIALIZATION
# =========================
app = FastAPI()

# Setup paths for static files
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")

# Ensure directories exist
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Mount static files (HTML/JS/CSS/Uploads)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Ensure Database Tables Exist
Base.metadata.create_all(bind=engine)


def ensure_schema_compatibility():
    """
    Adds missing columns on older databases without requiring manual migration.
    """
    with engine.begin() as connection:
        attachment_column_exists = connection.execute(
            text(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_name = 'complaints' AND column_name = 'attachment_url'
                """
            )
        ).first()
        if not attachment_column_exists:
            connection.execute(
                text("ALTER TABLE complaints ADD COLUMN attachment_url VARCHAR")
            )

        attachments_json_exists = connection.execute(
            text(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_name = 'complaints' AND column_name = 'attachments_json'
                """
            )
        ).first()
        if not attachments_json_exists:
            connection.execute(
                text("ALTER TABLE complaints ADD COLUMN attachments_json TEXT")
            )


ensure_schema_compatibility()

# =========================
# RATE LIMITER SETUP
# =========================
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# =========================
# PYDANTIC MODELS
# =========================
class TokenRequest(BaseModel):
    token: str = Field(..., min_length=20)

class CaptchaRequest(BaseModel):
    captcha_id: str
    captcha_answer: int


class MessageCreateRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=3000)

# =========================
# CAPTCHA STORE (In-Memory)
# =========================
captcha_store = {}


def get_user_from_token(token: Optional[str], db: Session) -> AnonymousUser:
    if not token:
        raise HTTPException(status_code=401, detail="Auth token missing")

    token_hash = hash_token(token)
    user = db.query(AnonymousUser).filter(AnonymousUser.token_hash == token_hash).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid session")
    return user


def get_admin_from_token(token: Optional[str], db: Session) -> User:
    admin = db.query(User).filter(User.token == token, User.is_admin == True).first()
    if not admin:
        raise HTTPException(status_code=401, detail="Invalid Admin Token")
    return admin


def get_complaint_for_user(complaint_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> Complaint:
    complaint = db.query(Complaint).filter(Complaint.id == complaint_id, Complaint.user_id == user_id).first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return complaint

# =========================
# USER ROUTES
# =========================

@app.get("/")
def read_root():
    # FIXED: Now looks in the ROOT folder where you moved index.html
    return FileResponse(os.path.join(BASE_DIR, "index.html"))

@app.get("/captcha")
def get_captcha(request: Request):
    a, b = random.randint(1, 9), random.randint(1, 9)
    captcha_id = str(random.randint(100000, 999999))
    captcha_store[captcha_id] = {"answer": a + b, "created": time.time()}
    return {"captcha_id": captcha_id, "question": f"{a} + {b} = ?"}

@app.post("/generate-token")
@limiter.limit("5/minute")
def create_token(request: Request, data: CaptchaRequest, db: Session = Depends(get_db)):
    if data.captcha_id not in captcha_store:
        raise HTTPException(status_code=400, detail="Invalid captcha")
    
    captcha_data = captcha_store.pop(data.captcha_id)
    if time.time() - captcha_data["created"] > 120:
        raise HTTPException(status_code=400, detail="Captcha expired")
    if data.captcha_answer != captcha_data["answer"]:
        raise HTTPException(status_code=400, detail="Wrong captcha")

    raw_token = generate_token()
    token_hash = hash_token(raw_token)
    new_user = AnonymousUser(token_hash=token_hash)
    db.add(new_user)
    db.commit()
    return {"token": raw_token}

@app.post("/login")
@limiter.limit("10/minute")
def login(request: Request, data: TokenRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(data.token)
    user = db.query(AnonymousUser).filter(AnonymousUser.token_hash == token_hash).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")
    return {"message": "Authenticated"}

# =========================
# UPDATED SUBMIT COMPLAINT (Form Data & Multimedia)
# =========================

@app.post("/submit-complaint")
@limiter.limit("5/minute")
async def submit_complaint(
    request: Request,
    token: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    attachment: Optional[UploadFile] = File(None),
    attachments: Optional[List[UploadFile]] = File(None),
    db: Session = Depends(get_db)
):
    # 1. Authenticate User via Token
    token_hash = hash_token(token)
    user = db.query(AnonymousUser).filter(AnonymousUser.token_hash == token_hash).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")

    # 2. Handle File Upload if present
    file_urls: List[str] = []
    files_to_process: List[UploadFile] = []
    if attachments:
        files_to_process.extend([f for f in attachments if f])
    if attachment:
        files_to_process.append(attachment)

    total_size = 0
    for incoming_file in files_to_process:
        contents = await incoming_file.read()
        if len(contents) > 15 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Each file must be under 15 MB")

        total_size += len(contents)
        if total_size > 75 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Total upload size must be under 75 MB")

        ext = os.path.splitext(incoming_file.filename or "")[1]
        unique_filename = f"{uuid.uuid4()}{ext}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)

        with open(file_path, "wb") as saved_file:
            saved_file.write(contents)

        file_urls.append(f"/static/uploads/{unique_filename}")

    # 3. Save to Database
    try:
        new_complaint = Complaint(
            title=title,
            description=description,
            user_id=user.id,
            attachment_url=file_urls[0] if file_urls else None,
            attachments_json=json.dumps(file_urls) if file_urls else None
        )
        db.add(new_complaint)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not save complaint")

    return {
        "message": "Complaint submitted successfully",
        "attachment": file_urls[0] if file_urls else None,
        "attachments": file_urls
    }

@app.get("/my-complaints")
def get_user_complaints(request: Request, x_auth_token: str = Header(None), db: Session = Depends(get_db)):
    user = get_user_from_token(x_auth_token, db)
    
    try:
        complaints = db.query(Complaint).filter(Complaint.user_id == user.id).all()
        output = []
        for c in complaints:
            attachments = []
            if c.attachments_json:
                try:
                    attachments = json.loads(c.attachments_json)
                except json.JSONDecodeError:
                    attachments = []

            if c.attachment_url and c.attachment_url not in attachments:
                attachments.insert(0, c.attachment_url)

            output.append(
                {
                    "id": str(c.id),
                    "title": c.title,
                    "description": c.description,
                    "status": c.status,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "attachment_url": c.attachment_url,
                    "attachments": attachments
                }
            )
        return output
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database query failed")


@app.get("/complaints/{complaint_id}/messages")
def get_user_complaint_messages(
    complaint_id: uuid.UUID,
    x_auth_token: str = Header(None),
    db: Session = Depends(get_db)
):
    user = get_user_from_token(x_auth_token, db)
    get_complaint_for_user(complaint_id, user.id, db)

    messages = (
        db.query(ComplaintMessage)
        .filter(ComplaintMessage.complaint_id == complaint_id)
        .order_by(ComplaintMessage.created_at.asc())
        .all()
    )

    return [
        {
            "id": str(m.id),
            "sender_role": m.sender_role,
            "message": m.message,
            "created_at": m.created_at.isoformat() if m.created_at else None
        }
        for m in messages
    ]


@app.post("/complaints/{complaint_id}/messages")
@limiter.limit("30/minute")
def add_user_complaint_message(
    request: Request,
    complaint_id: uuid.UUID,
    payload: MessageCreateRequest,
    x_auth_token: str = Header(None),
    db: Session = Depends(get_db)
):
    user = get_user_from_token(x_auth_token, db)
    get_complaint_for_user(complaint_id, user.id, db)
    cleaned_message = payload.message.strip()
    if not cleaned_message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    new_message = ComplaintMessage(
        complaint_id=complaint_id,
        sender_role="user",
        message=cleaned_message
    )
    db.add(new_message)
    db.commit()
    db.refresh(new_message)

    return {
        "id": str(new_message.id),
        "sender_role": new_message.sender_role,
        "message": new_message.message,
        "created_at": new_message.created_at.isoformat() if new_message.created_at else None
    }

# =========================
# ADMIN ROUTES
# =========================

@app.get("/admin-panel")
def get_admin_page():
    # Note: Ensure admin.html is in the static folder
    return FileResponse(os.path.join(STATIC_DIR, "admin.html"))

@app.get("/admin/complaints")
def view_complaints(x_admin_token: str = Header(None), db: Session = Depends(get_db)):
    get_admin_from_token(x_admin_token, db)

    complaints = db.query(Complaint).all()
    formatted = []
    for c in complaints:
        attachments = []
        if c.attachments_json:
            try:
                attachments = json.loads(c.attachments_json)
            except json.JSONDecodeError:
                attachments = []

        if c.attachment_url and c.attachment_url not in attachments:
            attachments.insert(0, c.attachment_url)

        formatted.append(
            {
                "id": str(c.id),
                "title": c.title,
                "description": c.description,
                "status": c.status,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "attachment_url": c.attachment_url,
                "attachments": attachments,
                # Backward compatible alias so older admin scripts also work
                "attachment": c.attachment_url
            }
        )

    return formatted


@app.get("/admin/complaints/{complaint_id}/messages")
def get_admin_complaint_messages(
    complaint_id: uuid.UUID,
    x_admin_token: str = Header(None),
    db: Session = Depends(get_db)
):
    get_admin_from_token(x_admin_token, db)
    complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")

    messages = (
        db.query(ComplaintMessage)
        .filter(ComplaintMessage.complaint_id == complaint_id)
        .order_by(ComplaintMessage.created_at.asc())
        .all()
    )

    return [
        {
            "id": str(m.id),
            "sender_role": m.sender_role,
            "message": m.message,
            "created_at": m.created_at.isoformat() if m.created_at else None
        }
        for m in messages
    ]


@app.post("/admin/complaints/{complaint_id}/messages")
@limiter.limit("30/minute")
def add_admin_complaint_message(
    request: Request,
    complaint_id: uuid.UUID,
    payload: MessageCreateRequest,
    x_admin_token: str = Header(None),
    db: Session = Depends(get_db)
):
    get_admin_from_token(x_admin_token, db)
    complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    cleaned_message = payload.message.strip()
    if not cleaned_message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    new_message = ComplaintMessage(
        complaint_id=complaint_id,
        sender_role="admin",
        message=cleaned_message
    )
    db.add(new_message)
    db.commit()
    db.refresh(new_message)

    return {
        "id": str(new_message.id),
        "sender_role": new_message.sender_role,
        "message": new_message.message,
        "created_at": new_message.created_at.isoformat() if new_message.created_at else None
    }

@app.patch("/admin/complaints/{complaint_id}/solve")
def mark_complaint_solved(
    complaint_id: uuid.UUID, 
    x_admin_token: str = Header(None), 
    db: Session = Depends(get_db)
):
    get_admin_from_token(x_admin_token, db)

    complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")

    complaint.status = "Solved"
    
    try:
        db.commit()
        return {"message": "Complaint marked as solved", "id": str(complaint.id)}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Database update failed")