from decimal import Decimal

from sqlalchemy import Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class SQLiteBase(DeclarativeBase):
    pass

class SQLiteProduct(SQLiteBase):
    __tablename__="product"

    id: Mapped[int] = mapped_column(primary_key=True)
    barcode: Mapped[str|None] = mapped_column(String(50), nullable=True, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False,)
    brand: Mapped[str|None] = mapped_column(String(100), nullable=True)
    category: Mapped[str] = mapped_column(String(50))
    unit: Mapped[str] = mapped_column(String(10), nullable=False)
    package_quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    package_unit: Mapped[str | None] = mapped_column(String(10), nullable=True)
