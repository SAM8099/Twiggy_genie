"""Typed inputs and outputs, shared by REST and MCP."""
from typing import Literal
from pydantic import BaseModel, Field

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class DishOut(BaseModel):
    id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    rating: float
    eta_minutes: int
    allowed: bool = Field(description="False if this user must not order it")
    blocked_reason: str | None = None


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    accepting_orders: bool
    matching_dishes: list[DishOut] = []


class SearchOut(BaseModel):
    restaurants: list[RestaurantOut]
    hidden_for_you: dict[str, int] = Field(
        default_factory=dict,
        description="Dishes that matched the request but are hidden by this user's diet or "
                    "allergens, counted by reason. Use it to explain an empty result.")


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


class CartItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartOut(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartItem]
    total: int
    eta_minutes: int | None


class PreviewOut(BaseModel):
    status: Literal["ready", "needs_acknowledgement"]
    confirmation_id: str | None = None
    expires_in_seconds: int | None = None
    warnings: list[str] = []
    cart: CartOut
    address: str


class OrderOut(BaseModel):
    order_id: str
    restaurant_name: str
    status: str
    items: list[CartItem]
    total: int
    address: str
    created_at: float
