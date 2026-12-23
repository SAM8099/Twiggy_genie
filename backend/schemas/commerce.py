
from pydantic import BaseModel, Field


class CartChange(BaseModel):
    dish_id: str
    quantity: int = 1
    mode: str = "add"
    replace_cart: bool = False


class PreviewIn(BaseModel):
    max_total: int | None = None
    confirm_large_order: bool = False
    acknowledge_over_budget: bool = False


class PlaceIn(BaseModel):
    confirmation_id: str