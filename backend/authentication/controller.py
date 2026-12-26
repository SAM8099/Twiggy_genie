import re
import secrets
import time
from statistics import mean
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app import config
from database import models as m
from services import guardrails as g
from services.errors import DomainError
from services.orders import digest

hasher = PasswordHasher()


def city_centre(db, city: str) -> tuple[str, float, float]:
    rows = db.scalars(select(m.Restaurant).where(m.Restaurant.city.ilike(city.strip()))).all()
    if not rows:
        raise DomainError("unknown_city", f"We do not deliver to '{city}' yet")
    return rows[0].city, mean(r.lat for r in rows), mean(r.lng for r in rows)


def create_user(db, *, email, password, diet, allergens, city, budget=500,
                address=None, lat=None, lng=None) -> m.User:
    city, centre_lat, centre_lng = city_centre(db, city)
    user = m.User(email=email.strip().lower(), password_hash=hasher.hash(password), diet=diet,
                  allergens=g.normalise_allergens(allergens), city=city, budget=budget,
                  address=address or f"Central {city}",
                  lat=centre_lat if lat is None else lat, lng=centre_lng if lng is None else lng)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DomainError("email_taken", "That email is already registered", 409)
    return user


def purge_expired_signups(db) -> None:
    db.execute(delete(m.PendingSignup).where(m.PendingSignup.expires_at < time.time()))


def request_signup(db, *, email, password, diet, allergens, city, budget=500,
                   address=None, lat=None, lng=None) -> str:
    clean_email = email.strip().lower()
    purge_expired_signups(db)
    if db.scalars(select(m.User).where(m.User.email == clean_email)).first():
        raise DomainError("email_taken", "That email is already registered", 409)
    city, centre_lat, centre_lng = city_centre(db, city)
    db.execute(delete(m.PendingSignup).where(m.PendingSignup.email == clean_email))
    token = secrets.token_urlsafe(32)
    db.add(m.PendingSignup(
        hash=digest(token),
        email=clean_email,
        password_hash=hasher.hash(password),
        diet=diet,
        allergens=g.normalise_allergens(allergens),
        city=city,
        address=address or f"Central {city}",
        lat=centre_lat if lat is None else lat,
        lng=centre_lng if lng is None else lng,
        budget=budget,
        expires_at=time.time() + config.SIGNUP_TTL_SECONDS,
    ))
    db.commit()
    return token


def confirm_signup(db, token: str) -> m.User:
    now = time.time()
    row = db.get(m.PendingSignup, digest(token or ""))
    if not row or row.expires_at < now:
        if row:
            db.delete(row)
        purge_expired_signups(db)
        db.commit()
        raise DomainError("invalid_verification",
                          "Verification link is invalid or expired. Please sign up again.")
    user = m.User(
        email=row.email, password_hash=row.password_hash, diet=row.diet,
        allergens=row.allergens, city=row.city, address=row.address,
        lat=row.lat, lng=row.lng, budget=row.budget,
    )
    db.add(user)
    db.delete(row)
    purge_expired_signups(db)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DomainError("email_taken", "That email is already registered", 409)
    return user


def issue_token(db, user) -> str:
    token = secrets.token_urlsafe(32)
    db.add(m.Token(hash=digest(token), user_id=user.id))
    db.commit()
    return token


def login(db, email: str, password: str) -> str:
    user = db.scalars(select(m.User).where(m.User.email == email.strip().lower())).first()
    try:
        if not user:
            raise VerificationError
        hasher.verify(user.password_hash, password)
    except VerificationError:
        raise DomainError("bad_login", "Wrong email or password", 401)
    return issue_token(db, user)


def user_for_header(db, authorization: str | None) -> m.User:
    scheme, _, token = (authorization or "").partition(" ")
    row = db.get(m.Token, digest(token)) if scheme.lower() == "bearer" and token else None
    if not row:
        raise DomainError("unauthorized", "Missing or invalid bearer token", 401)
    return db.get(m.User, row.user_id)

def validate_password(password: str) -> None:
    """Rules for new signups. Used only by the Signup model, so test tokens are unaffected."""
    missing = []
    if len(password) < 10:
        missing.append("at least 10 characters")
    if not re.search(r"[a-z]", password):
        missing.append("a lowercase letter")
    if not re.search(r"[A-Z]", password):
        missing.append("an uppercase letter")
    if not re.search(r"\d", password):
        missing.append("a number")
    if not re.search(r"[^A-Za-z0-9\s]", password):
        missing.append("a special character")
    if missing:
        raise DomainError("weak_password", "Password needs " + ", ".join(missing))