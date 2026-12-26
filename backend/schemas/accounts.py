from pydantic import BaseModel, Field, model_validator

from schemas.restaurant import Diet
from authentication.controller import validate_password
from services.errors import DomainError


class Profile(BaseModel):
    diet: Diet
    allergens: list[str] = []
    city: str
    budget: int = Field(500, gt=0)


class Signup(Profile):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    address: str
    lat: float | None = None
    lng: float | None = None
    
    @model_validator(mode="after")
    def check_password(self):
        try:
            validate_password(self.password)
        except DomainError as e:
            raise ValueError(e.message)  # pydantic turns this into a 422 error
        return self


class Login(BaseModel):
    email: str
    password: str


class VerifyEmail(BaseModel):
    token: str


class ProfileUpdate(Profile):
    address: str
    lat: float | None = None
    lng: float | None = None


def public(user):
    return {k: getattr(user, k) for k in
            ("email", "diet", "allergens", "city", "address", "lat", "lng", "budget")}