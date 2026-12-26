import math

from sqlalchemy import select

from app import config
from schemas import restaurant as s
from services import guardrails as g
from database import models as m
from services.errors import DomainError


def travel_minutes(user, restaurant) -> float:
    """Straight-line (haversine) distance at an assumed average speed."""
    lat1, lng1, lat2, lng2 = map(math.radians, (user.lat, user.lng, restaurant.lat, restaurant.lng))
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a)) / config.SPEED_KMH * 60


def dish_out(user, restaurant, dish) -> s.DishOut:
    reason = g.blocked_reason(user, dish)
    return s.DishOut(
        id=dish.id, name=dish.name, price=dish.price, veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly, spice_level=dish.spice_level,
        allergens=dish.allergens, rating=dish.rating,
        eta_minutes=math.ceil(dish.prep_minutes + travel_minutes(user, restaurant)),
        allowed=reason is None, blocked_reason=reason,
    )


def restaurant_out(r, dishes=()) -> s.RestaurantOut:
    return s.RestaurantOut(
        id=r.id, name=r.name, city=r.city, cuisine=r.cuisine, rating=r.rating,
        price_band=r.price_band, accepting_orders=g.is_accepting(r), matching_dishes=list(dishes),
    )


def search(db, user, *, query=None, cuisine=None, veg_only=False, max_price=None,
           min_rating=None, max_eta=None, min_spice=None, max_spice=None, limit=8) -> s.SearchOut:
    """Only open restaurants in the user's city, and only dishes this user may eat."""
    stmt = select(m.Restaurant).where(m.Restaurant.city == user.city)
    results, hidden = [], {}
    for r in db.scalars(stmt):
        if not g.is_accepting(r):
            continue
        if cuisine and cuisine.lower() != r.cuisine.lower():
            continue
        if min_rating and r.rating < min_rating:
            continue
        dishes = []
        for d in db.scalars(select(m.Dish).where(m.Dish.restaurant_id == r.id)):
            out = dish_out(user, r, d)
            words = (query or "").lower().split()
            name_hit = all(w in d.name.lower() for w in words)
            matches = (name_hit
                       and not (veg_only and d.veg_type != "veg")
                       and not (max_price is not None and d.price > max_price)
                       and not (max_eta is not None and out.eta_minutes > max_eta)
                       and not (min_spice is not None and d.spice_level < min_spice)
                       and not (max_spice is not None and d.spice_level > max_spice))
            if matches and out.allowed:
                dishes.append(out)
            elif matches:  
                hidden[out.blocked_reason] = hidden.get(out.blocked_reason, 0) + 1
        if dishes:
            dishes.sort(key=lambda x: (-x.rating, x.price))
            results.append(restaurant_out(r, dishes[:5]))
    results.sort(key=lambda x: (-x.rating, x.id))
    return s.SearchOut(restaurants=results[: max(1, min(limit, 20))], hidden_for_you=hidden)


def menu(db, user, restaurant_id: str) -> s.MenuOut:
    r = db.get(m.Restaurant, restaurant_id)
    if not r:
        raise DomainError("not_found", "No such restaurant", 404)
    dishes = db.scalars(select(m.Dish).where(m.Dish.restaurant_id == r.id).order_by(m.Dish.id))
    return s.MenuOut(restaurant=restaurant_out(r), dishes=[dish_out(user, r, d) for d in dishes])
