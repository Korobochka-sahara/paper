from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.enums.household import HouseholdRole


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


class User(SQLiteBase):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )
    username: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )
    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

class Household(SQLiteBase):
    __tablename__ = "household"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )


class HouseholdMember(SQLiteBase):
    __tablename__ = "household_member"

    household_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("household.id", ondelete="CASCADE"),
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
    )

    role: Mapped[HouseholdRole] = mapped_column(
        Enum(HouseholdRole, name="household_role"),
        nullable=False,
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=func.now(),
        server_default=func.now(),
        nullable=False,
    )

    user = relationship("User")

    __table_args__ = (
        Index("ix_household_member_user_id", "user_id"),
    )


class InventoryItem(SQLiteBase):
    __tablename__ = "inventory_item"

    household_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("household.id", ondelete="CASCADE"),
        primary_key=True,
    )

    product_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("product.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    # InventoryItem.quantity не имеет собственной единицы измерения.
    # Его единица определяется через InventoryItem.product_id -> Product.unit.
    #
    # Например:
    #   Product.unit = "pcs" -> quantity = количество упаковок
    #   Product.unit = "kg"  -> quantity = вес в килограммах
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(10, 3),
        server_default=text("0"),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint('quantity >= 0', name='ck_inventory_quantity_nonnegative'),
    )


class TrackedProduct(SQLiteBase):
    __tablename__ = "tracked_product"

    household_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("household.id", ondelete="CASCADE"),
        primary_key=True,
    )

    product_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("product.id", ondelete="CASCADE"),
        primary_key=True,
    )

    minimum_quantity: Mapped[Decimal] = mapped_column(
        Numeric(10, 3),
        server_default=text("1"),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint('minimum_quantity > 0', name='ck_tracked_minimum_positive'),
    )


class RefreshToken(SQLiteBase):
    __tablename__ = "refresh_token"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    token_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user = relationship("User")
