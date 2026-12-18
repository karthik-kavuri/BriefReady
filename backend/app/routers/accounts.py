"""Shared account implementation with role-specific login and signup routes."""
import re
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.account_models import FreelancerAccount, FreelancerLogin
from app.collaboration_models import ClientConnection
from app.config import settings
from app.db import get_db
from app.ratelimit import limit
from app.services import collaboration as c
from app.session import ACCOUNT_COOKIE, COOKIE, active_account, signup_session

router = APIRouter(prefix="/account")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SESSION_DAYS = 30
Workspace = Literal["freelancer", "client"]


class Login(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    username: str | None = Field(default=None, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def one_identifier(self):
        if bool(self.email) == bool(self.username):
            raise ValueError("Enter your email and password.")
        return self


class Signup(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class PasswordUpdate(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)


def account_payload(account):
    return {"id": account.id, "email": account.email or "", "role": account.role,
            "username": account.username, "name": account.display_name}


def claim_guest_connections(db, account, request):
    key = c.browser_hash(request)
    if not key:
        return
    rows = db.scalars(select(ClientConnection).where(
        ClientConnection.browser_hash == key, ClientConnection.account_id.is_(None),
    )).all()
    for row in rows:
        if account.role != "client":
            continue
        existing = db.scalar(select(ClientConnection.id).where(
            ClientConnection.account_id == account.id, ClientConnection.member_id == row.member_id,
        ))
        if existing:
            db.delete(row)
        else:
            row.account_id = account.id


def create_login(db, account, request, response):
    token = token_urlsafe(36)
    db.add(FreelancerLogin(token_hash=c.digest(token), account_id=account.id, expires_at=c.session_expiry()))
    claim_guest_connections(db, account, request)
    db.commit()
    response.delete_cookie(COOKIE, secure=settings.cookie_secure, httponly=True, samesite="lax", path="/")
    response.set_cookie(ACCOUNT_COOKIE, token, max_age=SESSION_DAYS * 86400,
                        secure=settings.cookie_secure, httponly=True, samesite="lax", path="/")
    return {"account": account_payload(account)}


def _validate_signup(body: Signup) -> tuple[str, str]:
    name = body.name.strip()
    email = body.email.strip().casefold()
    if not name:
        raise HTTPException(422, "Enter your full name.")
    if not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(422, "Enter a valid email address.")
    if body.password != body.confirm_password:
        raise HTTPException(422, "Passwords do not match.")
    return name, email


def _signup(role: Workspace, body: Signup, request: Request, response: Response, db: Session):
    limit(request, "owner_credentials", 10)
    name, email = _validate_signup(body)
    if active_account(request, db):
        raise HTTPException(409, "Sign out of your current account first.")
    owner = signup_session(request, response, db, role)
    account = FreelancerAccount(owner_session_id=owner.id, username=None, email=email, role=role,
                                display_name=name, password_hash=c.encode_password(body.password))
    db.add(account)
    try:
        db.flush()
        return create_login(db, account, request, response)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account already exists with that email address.") from None


@router.get("")
def account_status(request: Request, db: Session = Depends(get_db)):
    account = active_account(request, db)
    return {"account": account_payload(account) if account else None}


@router.post("/signup", status_code=201)
def signup(body: Signup, request: Request, response: Response, db: Session = Depends(get_db)):
    return _signup("freelancer", body, request, response, db)


@router.post("/{role}/signup", status_code=201)
def workspace_signup(role: Workspace, body: Signup, request: Request, response: Response,
                     db: Session = Depends(get_db)):
    return _signup(role, body, request, response, db)


def _login(role: Workspace, body: Login, request: Request, response: Response, db: Session):
    limit(request, "owner_credentials", 8)
    if body.email:
        email = body.email.strip().casefold()
        account = db.scalar(select(FreelancerAccount).where(FreelancerAccount.email == email)) if EMAIL_PATTERN.fullmatch(email) else None
    else:
        username = body.username.strip().casefold()
        account = db.scalar(select(FreelancerAccount).where(FreelancerAccount.username == username))
    valid = c.verify_password(body.password, account.password_hash if account else "")
    if not account or not valid or account.role != role:
        raise HTTPException(401, "Incorrect email or password.")
    current = active_account(request, db)
    if current:
        if current.id == account.id:
            return {"account": account_payload(account)}
        raise HTTPException(409, "Sign out of your current account before signing in to another workspace.")
    return create_login(db, account, request, response)


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    return _login("freelancer", body, request, response, db)


@router.post("/{role}/login")
def workspace_login(role: Workspace, body: Login, request: Request, response: Response,
                    db: Session = Depends(get_db)):
    return _login(role, body, request, response, db)


@router.patch("")
def update_profile(body: ProfileUpdate, request: Request, db: Session = Depends(get_db)):
    account = active_account(request, db)
    if not account:
        raise HTTPException(401, "Sign in to update account settings.")
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter your full name.")
    account.display_name = name
    db.commit()
    return {"account": account_payload(account)}


@router.post("/password")
def change_password(body: PasswordUpdate, request: Request, db: Session = Depends(get_db)):
    account = active_account(request, db)
    if not account:
        raise HTTPException(401, "Sign in to change your password.")
    if not c.verify_password(body.current_password, account.password_hash):
        raise HTTPException(401, "Current password is incorrect.")
    if body.new_password != body.confirm_password:
        raise HTTPException(422, "Passwords do not match.")
    account.password_hash = c.encode_password(body.new_password)
    current_token = request.cookies.get(ACCOUNT_COOKIE, "")
    current_hash = c.digest(current_token) if current_token else ""
    db.query(FreelancerLogin).filter(FreelancerLogin.account_id == account.id,
                                    FreelancerLogin.token_hash != current_hash).delete(synchronize_session=False)
    db.commit()
    return {"ok": True}


@router.delete("/session", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(ACCOUNT_COOKIE, "")
    row = db.get(FreelancerLogin, c.digest(token)) if 32 <= len(token) <= 100 else None
    if row:
        db.delete(row)
        db.commit()
    response.delete_cookie(ACCOUNT_COOKIE, secure=settings.cookie_secure, httponly=True, samesite="lax", path="/")
    response.delete_cookie(COOKIE, secure=settings.cookie_secure, httponly=True, samesite="lax", path="/")
    response.delete_cookie(c.COOKIE, secure=settings.cookie_secure, httponly=True, samesite="lax", path="/")
