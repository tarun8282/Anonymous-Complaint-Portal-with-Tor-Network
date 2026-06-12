from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database import get_db
from models import AnonymousUser
from security import hash_token

from fastapi import Depends, HTTPException, Header
from sqlalchemy.orm import Session
from database import get_db
from models import User




router = APIRouter()

@router.post("/login")
def login(token: str, db: Session = Depends(get_db)):
    token_hash = hash_token(token)

    user = db.query(AnonymousUser).filter(
        AnonymousUser.token_hash == token_hash
    ).first()

    if not user:
        return {"error": "Invalid token"}

    return {"message": "Authenticated", "user_id": user.id}


@router.post("/login")
def get_admin(
    authorization: str = Header(None),
    db: Session = Depends(get_db)
):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing token")

    token = authorization.replace("Bearer ", "")

    user = db.query(User).filter(User.token == token).first()

    if not user or not user.is_admin:
        raise HTTPException(status_code=403, detail="Not authorized")

    return user
