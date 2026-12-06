from sqlite3 import SQLITE_CONSTRAINT_UNIQUE

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.storage.sqlite.models import User
from app.schemas.auth import RegisterRequest

from datetime import datetime, timedelta, timezone
import hashlib

from app.storage.sqlite.models import RefreshToken
from app.security import REFRESH_TOKEN_EXPIRE_DAYS, create_refresh_token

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

def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email))

    if user is None:
        return None

    if  not password_hash.verify(password, user.password_hash):
        return None

    return user

def save_refresh_token(
    db: Session,
    user_id: int,
    refresh_token: str,
) -> RefreshToken:
    token_hash = hashlib.sha256(
        refresh_token.encode()
    ).hexdigest()

    refresh_token_record = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        ),
        created_at=datetime.now(timezone.utc),
    )

    db.add(refresh_token_record)

    return refresh_token_record


def revoke_refresh_token(
    db: Session,
    refresh_token: str,
) -> None:
    token_hash = hashlib.sha256(
        refresh_token.encode()
    ).hexdigest()

    refresh_token_record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash
        ).execution_options(populate_existing=True)
    )

    if (
        refresh_token_record is not None
        and refresh_token_record.revoked_at is None
    ):
        refresh_token_record.revoked_at = datetime.now(timezone.utc)


def cleanup_refresh_tokens(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    stmt = select(RefreshToken).where(
        (RefreshToken.expires_at < datetime.now(timezone.utc))
        |
        (
            (RefreshToken.revoked_at.is_not(None))
            & (RefreshToken.revoked_at < cutoff)
        )
    )

    tokens = db.scalars(stmt).all()

    for token in tokens:
        db.delete(token)

    db.commit()

    return len(tokens)
