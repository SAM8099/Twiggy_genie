"""Preview, place, track and cancel. The confirmation id is enforced here, in code."""
import hashlib
import secrets
import time

from sqlalchemy import select, update

from services import cart as carts, mailer
from app import config
from schemas.restaurant import PreviewOut, OrderOut
from services import guardrails as g
from database import models as m
from services.errors import DomainError

STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _checked_cart(db, user):
    """Re-run every rule: the profile or opening state may have changed since adding."""
    cart = carts.locked_cart(db, user)
    if not cart.items:
        raise DomainError("empty_cart", "The cart is empty")
    restaurant = db.get(m.Restaurant, cart.restaurant_id)
    for dish_id in cart.items:
        g.check_orderable(user, restaurant, db.get(m.Dish, dish_id))
    return cart, carts.describe(db, user, cart)


def preview(db, user, *, max_total: int | None = None, confirm_large_order: bool = False,
            acknowledge_over_budget: bool = False) -> PreviewOut:
    cart, summary = _checked_cart(db, user)
    if max_total is not None and summary.total > max_total:
        raise DomainError("over_budget", f"Total ₹{summary.total} exceeds the limit of ₹{max_total}")

    warnings, blocked = [], False
    if summary.total > config.LARGE_ORDER:
        warnings.append(f"Large order: ₹{summary.total} is above ₹{config.LARGE_ORDER}. "
                        "Ask the user again, then set confirm_large_order=true.")
        blocked |= not confirm_large_order
    if max_total is None and summary.total > user.budget:
        warnings.append(f"Total ₹{summary.total} is above the usual budget of ₹{user.budget}. "
                        "Ask the user, then set acknowledge_over_budget=true.")
        blocked |= not acknowledge_over_budget
    if blocked:
        db.rollback()
        return PreviewOut(status="needs_acknowledgement", warnings=warnings,
                            cart=summary, address=user.address)

    confirmation_id = secrets.token_urlsafe(18)
    db.add(m.Confirmation(hash=digest(confirmation_id), user_id=user.id, cart_version=cart.version,
                          total=summary.total, address=user.address,
                          expires_at=time.time() + config.CONFIRM_TTL, used=False))
    db.commit()
    return PreviewOut(status="ready", confirmation_id=confirmation_id, warnings=warnings,
                        expires_in_seconds=config.CONFIRM_TTL, cart=summary, address=user.address)


def place(db, user, confirmation_id: str) -> OrderOut:
    cart, summary = _checked_cart(db, user)
    conf = db.get(m.Confirmation, digest(confirmation_id or ""))
    if (not conf or conf.user_id != user.id or conf.used or conf.expires_at < time.time()
            or conf.cart_version != cart.version or conf.total != summary.total
            or conf.address != user.address):
        raise DomainError("invalid_confirmation",
                          "Confirmation id is missing, expired, used or outdated. Preview again.")
    # Conditional update: of two simultaneous calls, only one can flip used.
    claimed = db.execute(update(m.Confirmation)
                         .where(m.Confirmation.hash == conf.hash, m.Confirmation.used.is_(False))
                         .values(used=True))
    if claimed.rowcount != 1:
        raise DomainError("invalid_confirmation", "Confirmation id was already used")
    order = m.Order(id="O" + secrets.token_hex(6), user_id=user.id, restaurant_id=cart.restaurant_id,
                    items=[i.model_dump() for i in summary.items], total=summary.total,
                    address=user.address, created_at=time.time(), cancelled=False)
    db.add(order)
    cart.items, cart.restaurant_id = {}, None
    cart.version += 1
    db.commit()
    out = describe(db, order)
    mailer.schedule_order_emails(out.order_id, user.email, out.restaurant_name, out.total, out.address)
    return out


def status_of(order, now: float | None = None) -> str:
    """The simulator: status is derived from the order's age, so no worker is needed."""
    if order.cancelled:
        return "CANCELLED"
    step = int(((now or time.time()) - order.created_at) // config.SIM_STEP)
    return STAGES[max(0, min(step, len(STAGES) - 1))]


def describe(db, order) -> OrderOut:
    return OrderOut(order_id=order.id, status=status_of(order), items=order.items,
                      restaurant_name=db.get(m.Restaurant, order.restaurant_id).name,
                      total=order.total, address=order.address, created_at=order.created_at)


def history(db, user, limit=10, since: float | None = None) -> list[OrderOut]:
    stmt = select(m.Order).where(m.Order.user_id == user.id)
    if since is not None:
        stmt = stmt.where(m.Order.created_at >= since)
    stmt = stmt.order_by(m.Order.created_at.desc()).limit(limit)
    return [describe(db, o) for o in db.scalars(stmt)]


def _own_order(db, user, order_id):
    if order_id:
        order = db.get(m.Order, order_id)
    else:
        order = db.scalars(select(m.Order).where(m.Order.user_id == user.id)
                           .order_by(m.Order.created_at.desc())).first()
    if not order or order.user_id != user.id:
        raise DomainError("not_found", "No such order", 404)
    return order


def track(db, user, order_id: str | None = None) -> OrderOut:
    return describe(db, _own_order(db, user, order_id))


def cancel(db, user, order_id: str) -> OrderOut:
    order = _own_order(db, user, order_id)
    if status_of(order) not in ("PLACED", "ACCEPTED"):
        raise DomainError("cannot_cancel", f"Order is already {status_of(order)}")
    order.cancelled = True
    db.commit()
    out = describe(db, order)
    mailer.schedule_order_emails(out.order_id, user.email, out.restaurant_name, out.total, out.address)
    return out
