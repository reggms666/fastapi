from fastapi import FastAPI, HTTPException, Query, Path, status
from typing import Any, Dict, Optional, List
from sqlalchemy import create_engine, select
from sqlalchemy.orm import declarative_base, mapped_column, Mapped, Session
from sqlalchemy import Integer, String, Float
import datetime

DATABASE_URL = "sqlite:///lab.db"
engine = create_engine(DATABASE_URL)
Base = declarative_base()


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    in_stock: Mapped[int] = mapped_column(Integer, default=1)
    category: Mapped[str] = mapped_column(String, default="other")
    created_at: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "price": self.price,
            "description": self.description,
            "in_stock": bool(self.in_stock),
            "category": self.category,
            "created_at": self.created_at,
        }

Base.metadata.create_all(bind=engine)

app = FastAPI(title="FastAPI + SQLite (ORM)")


def validate_item(data: Dict[str, Any]):
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Body must be a JSON object")
    if "name" not in data or not isinstance(data["name"], str) or len(data["name"].strip()) < 2:
        raise HTTPException(status_code=400, detail="Invalid or missing 'name'")
    if "price" not in data or not isinstance(data["price"], (int, float)) or data["price"] < 0:
        raise HTTPException(status_code=400, detail="Invalid or missing 'price'")
    if "category" in data and not isinstance(data["category"], str):
        raise HTTPException(status_code=400, detail="Field 'category' must be a string")


@app.get("/")
def read_root():
    return {"message": "FastAPI ORM is working!", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok", "message": "ORM Server is running"}


@app.get("/items")
def list_items(
        q: Optional[str] = Query(None, description="поиск по имени/описанию"),
        category: Optional[str] = Query(None, description="фильтр по категории"),
        in_stock: Optional[bool] = Query(None, description="фильтр по наличию"),
        offset: int = Query(0, ge=0, description="смещение"),
        limit: int = Query(50, ge=1, le=100, description="лимит"),
        sort: Optional[str] = Query(None, description="поле для сортировки (created_at)"),
        order: Optional[str] = Query("desc", description="порядок сортировки: asc или desc")
):
    with Session(engine) as session:
        stmt = select(Item)

        if q:
            ql = f"%{q.lower()}%"
            stmt = stmt.where(Item.name.ilike(ql) | Item.description.ilike(ql))
        if category is not None:
            stmt = stmt.where(Item.category == category)
        if in_stock is not None:
            stmt = stmt.where(Item.in_stock == (1 if in_stock else 0))

        if sort == "created_at":
            if order and order.lower() == "asc":
                stmt = stmt.order_by(Item.created_at.asc())
            else:
                stmt = stmt.order_by(Item.created_at.desc())
        else:
            stmt = stmt.order_by(Item.id.desc())

        stmt = stmt.offset(offset).limit(limit)
        items = session.scalars(stmt).all()

        return {
            "items": [i.to_dict() for i in items],
            "total": len(items),
            "filters_applied": {
                "q": q,
                "category": category,
                "in_stock": in_stock,
                "sort": sort,
                "order": order,
                "offset": offset,
                "limit": limit
            }
        }

@app.get("/items/{item_id}")
def get_item(item_id: int = Path(..., ge=1, description="ID товара")):
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        return item.to_dict()


@app.post("/items", status_code=status.HTTP_201_CREATED)
def create_item(payload: Dict[str, Any]):
    validate_item(payload)

    now = datetime.datetime.now().isoformat()
    item = Item(
        name=payload["name"].strip(),
        price=float(payload["price"]),
        description=payload.get("description"),
        in_stock=1 if bool(payload.get("in_stock", True)) else 0,
        category=payload.get("category", "other"),
        created_at=now,
    )

    with Session(engine) as session:
        session.add(item)
        session.commit()
        session.refresh(item)
        return item.to_dict()


@app.put("/items/{item_id}")
def update_item(item_id: int, payload: Dict[str, Any]):
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        current_data = item.to_dict()
        merged_data = {**current_data, **payload}

        validate_item(merged_data)

        item.name = merged_data["name"].strip()
        item.price = float(merged_data["price"])
        item.description = merged_data.get("description")
        item.in_stock = 1 if bool(merged_data.get("in_stock", True)) else 0
        item.category = merged_data.get("category", "other")

        session.commit()
        session.refresh(item)
        return item.to_dict()


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int = Path(..., ge=1, description="ID товара")):
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")

        session.delete(item)
        session.commit()

    return None