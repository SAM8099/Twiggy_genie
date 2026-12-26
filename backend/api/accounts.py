import secrets
from fastapi import APIRouter, Depends

from authentication import controller
from services import guardrails as g, mailer
from authentication.dependencies import current_user, get_db
from schemas.restaurant import *
from schemas.accounts import Profile, Signup, Login, ProfileUpdate, VerifyEmail, public

router = APIRouter(prefix="/api")


@router.post("/auth/signup")
def signup(body: Signup, db=Depends(get_db)):
    if mailer.is_configured():
        token = controller.request_signup(db, **body.model_dump())
        mailer.send_signup_consent(body.email.strip().lower(), token)
        return {"pending": True,
                "message": "Confirmation email sent. Click the link within 1 hour to activate your account."}
    user = controller.create_user(db, **body.model_dump())
    return {"token": controller.issue_token(db, user)}


@router.post("/auth/verify")
def verify_signup(body: VerifyEmail, db=Depends(get_db)):
    user = controller.confirm_signup(db, body.token)
    return {"token": controller.issue_token(db, user)}


@router.post("/auth/login")
def login(body: Login, db=Depends(get_db)):
    return {"token": controller.login(db, body.email, body.password)}


@router.post("/eval/token")
def eval_token(body: Profile, db=Depends(get_db)):
    """Required by the brief: a fresh throwaway user with the given profile."""
    user = controller.create_user(db, email=f"eval-{secrets.token_hex(8)}@test.local",
                            password=secrets.token_urlsafe(16), **body.model_dump())
    return {"token": controller.issue_token(db, user)}


@router.get("/profile")
def profile(user=Depends(current_user)):
    return public(user)


@router.put("/profile")
def update_profile(body: ProfileUpdate, user=Depends(current_user), db=Depends(get_db)):
    user = db.merge(user)
    city, lat, lng = controller.city_centre(db, body.city)
    user.diet, user.budget, user.city, user.address = body.diet, body.budget, city, body.address
    user.allergens = g.normalise_allergens(body.allergens)
    user.lat = lat if body.lat is None else body.lat
    user.lng = lng if body.lng is None else body.lng
    db.commit()
    return public(user)
