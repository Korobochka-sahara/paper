from sqlite3 import SQLITE_CONSTRAINT_UNIQUE

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.auth import RegisterRequest

password_hash = PasswordHash.recommended()


def register_user( db: Session, user_data: RegisterRequest) -> User:
    existing_email = db.scalar(select(User).where(User.email == user_data.email))

    if existing_email is not None:
        raise ValueError("Email already registered")

    hashed_password = password_hash.hash(user_data.password)

    user = User(email=user_data.email, username = user_data.username, password_hash = hashed_password)

    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_UNIQUE:
            raise ValueError("Email already registered") from error
        raise
    db.refresh(user)

    return user