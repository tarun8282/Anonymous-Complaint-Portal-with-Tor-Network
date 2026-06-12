from fastapi import FastAPI, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from database import get_db
from models import Complaint
from auth import get_admin

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")

# Admin HTML page
@app.get("/")
def admin_home():
    return FileResponse("static/admin.html")

# Admin complaints endpoint
@app.get("/admin/complaints")
def view_complaints(
    admin=Depends(get_admin),
    db: Session = Depends(get_db)
):
    complaints = db.query(Complaint).all()
    return complaints
