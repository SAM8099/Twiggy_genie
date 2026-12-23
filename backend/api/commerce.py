import asyncio
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from database.config import Session
from services import search
from authentication.dependencies import current_user, get_db
from schemas.restaurant import SearchOut, MenuOut, CartOut, PreviewOut, OrderOut
from schemas.commerce import CartChange, PlaceIn, PreviewIn

from services import cart, orders

router = APIRouter(prefix="/api")


@router.get("/restaurants", response_model=SearchOut)
def restaurants(query: str | None = None, cuisine: str | None = None, veg_only: bool = False,
                max_price: int | None = None, min_rating: float | None = None,
                max_eta: int | None = None, limit: int = 20,
                user=Depends(current_user), db=Depends(get_db)):
    return search.search(db, user, query=query, cuisine=cuisine, veg_only=veg_only,
                         max_price=max_price, min_rating=min_rating, max_eta=max_eta, limit=limit)


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def menu(restaurant_id: str, user=Depends(current_user), db=Depends(get_db)):
    return search.menu(db, user, restaurant_id)


@router.get("/cart", response_model=CartOut)
def view_cart(user=Depends(current_user), db=Depends(get_db)):
    return cart.view(db, user)


@router.post("/cart/items", response_model=CartOut)
def change_cart(body: CartChange, user=Depends(current_user), db=Depends(get_db)):
    return cart.add(db, user, **body.model_dump())


@router.post("/orders/preview", response_model=PreviewOut)
def preview(body: PreviewIn, user=Depends(current_user), db=Depends(get_db)):
    return orders.preview(db, user, **body.model_dump())


@router.post("/orders", response_model=OrderOut)
def place(body: PlaceIn, user=Depends(current_user), db=Depends(get_db)):
    return orders.place(db, user, body.confirmation_id)


@router.get("/orders", response_model=list[OrderOut])
def my_orders(user=Depends(current_user), db=Depends(get_db)):
    return orders.history(db, user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def track(order_id: str, user=Depends(current_user), db=Depends(get_db)):
    return orders.track(db, user, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: str, user=Depends(current_user), db=Depends(get_db)):
    return orders.cancel(db, user, order_id)


@router.get("/orders/{order_id}/events")
def events(order_id: str, user=Depends(current_user), db=Depends(get_db)):
    """Server-sent events: one message per status change."""
    orders.track(db, user, order_id)  # fail early if it is not this user's order

    async def stream():
        last = None
        while last not in ("DELIVERED", "CANCELLED"):
            with Session() as session:
                order = orders.track(session, user, order_id)
            if order.status != last:
                last = order.status
                yield f"data: {order.model_dump_json()}\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(stream(), media_type="text/event-stream")
