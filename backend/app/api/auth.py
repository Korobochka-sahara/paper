from fastapi import APIRouter, Depends, HTTPException, status

from app.storage.contracts import Storage
from app.storage.factory import get_storage
from app.schemas.auth import UserResponse
from app.schemas.auth import (
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    get_current_user,
)
from app.storage.errors import RefreshTokenConflictError



router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    user_data: RegisterRequest,
    db: Storage = Depends(get_storage),
):
    try:
        return db.register_user(user_data)

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )


@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    login_data: LoginRequest,
    db: Storage = Depends(get_storage),
):
    user = db.authenticate_user(login_data.email,
        login_data.password,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)

    db.save_refresh_token(user.id,
    refresh_token,
    )

    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
)
def refresh(
    refresh_data: RefreshTokenRequest,
    db: Storage = Depends(get_storage),
):
    user_id = decode_refresh_token(
        refresh_data.refresh_token,
        db,
    )

    user = db.get_user(user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Старый refresh token больше нельзя использовать
    db.revoke_refresh_token(refresh_data.refresh_token,
    )

    # Создаём новую пару токенов
    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)

    db.save_refresh_token(user.id,
        refresh_token,
    )

    try:
        db.commit()
    except RefreshTokenConflictError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        ) from error

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def logout(
    refresh_data: RefreshTokenRequest,
    db: Storage = Depends(get_storage),
):
    db.revoke_refresh_token(refresh_data.refresh_token,
    )

    db.commit()


@router.get(
    "/me",
    response_model=UserResponse,
)
def get_me(
    current_user: UserResponse = Depends(get_current_user),
):
    return current_user