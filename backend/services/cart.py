import math

from schemas import restaurant as s
from services import guardrails as g
from database import models as m
from services.errors import DomainError
from services.search import travel_minutes

MAX_QTY = 50


def locked_cart(db, user) -> m.Cart:
    """Lock the row so the cart cannot change while an order is being placed (Postgres)."""
    cart = db.get(m.Cart, user.id, with_for_update=True)
    if not cart:
        cart = m.Cart(user_id=user.id, restaurant_id=None, items={}, version=0)
        db.add(cart)
    return cart


def describe(db, user, cart: m.Cart | None) -> s.CartOut:
    if not cart or not cart.items:
        return s.CartOut(restaurant_id=None, restaurant_name=None, items=[], total=0, eta_minutes=None)
    r = db.get(m.Restaurant, cart.restaurant_id)
    items, prep = [], 0
    for dish_id, qty in cart.items.items():
        d = db.get(m.Dish, dish_id)
        prep = max(prep, d.prep_minutes)
        items.append(s.CartItem(dish_id=d.id, name=d.name, quantity=qty,
                                unit_price=d.price, line_total=d.price * qty))
    return s.CartOut(restaurant_id=r.id, restaurant_name=r.name, items=items,
                     total=sum(i.line_total for i in items),
                     eta_minutes=math.ceil(prep + travel_minutes(user, r)))


def view(db, user) -> s.CartOut:
    return describe(db, user, db.get(m.Cart, user.id))


def add(db, user, dish_id: str, quantity: int = 1, mode: str = "add",
        replace_cart: bool = False) -> s.CartOut:
    """mode="add" increases the quantity; mode="set" replaces it, and 0 removes the dish."""
    if mode not in ("add", "set"):
        raise DomainError("bad_mode", "mode must be 'add' or 'set'")
    dish = db.get(m.Dish, dish_id)
    if not dish:
        raise DomainError("not_found", "No such dish", 404)
    cart = locked_cart(db, user)
    items = dict(cart.items)
    qty = quantity if mode == "set" else items.get(dish_id, 0) + quantity
    if quantity < 0 or (mode == "add" and quantity == 0) or qty > MAX_QTY:
        raise DomainError("bad_quantity", f"Quantity must be between 1 and {MAX_QTY}")

    if qty == 0:  # removing is always allowed
        items.pop(dish_id, None)
    else:
        g.check_orderable(user, db.get(m.Restaurant, dish.restaurant_id), dish)
        if items and cart.restaurant_id != dish.restaurant_id:
            if not replace_cart:
                raise DomainError("different_restaurant",
                                  "Cart has items from another restaurant. Ask the user, "
                                  "then retry with replace_cart=true.")
            items = {}
        cart.restaurant_id = dish.restaurant_id
        items[dish_id] = qty

    cart.items = items
    cart.restaurant_id = cart.restaurant_id if items else None
    cart.version += 1
    db.commit()
    return describe(db, user, cart)
