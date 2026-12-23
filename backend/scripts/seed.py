"""Load the dataset once. Run: python -m scripts.seed"""
import json

from sqlalchemy import func, select

from app import config
from database.config import Base, Session, engine
from database import models as m


def seed() -> None:
    Base.metadata.create_all(engine)
    with Session() as db:
        if db.scalar(select(func.count()).select_from(m.Restaurant)):
            return
        for model, name in ((m.Restaurant, "restaurants.json"), (m.Dish, "dishes.json")):
            rows = json.loads((config.DATA_DIR / name).read_text(encoding="utf-8"))
            db.add_all(model(**row) for row in rows)
            db.flush()
        db.commit()


if __name__ == "__main__":
    seed()
    print("Seeded")
