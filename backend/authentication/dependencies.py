from fastapi import Depends, Header

from authentication import controller as auth
from database.config import Session


def get_db():
    with Session() as db:
        yield db


def current_user(authorization: str | None = Header(None), db=Depends(get_db)):
    return auth.user_for_header(db, authorization)
