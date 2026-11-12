from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Numeric, DateTime, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TrackedProduct(Base):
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

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint('minimum_quantity > 0', name='ck_tracked_minimum_positive'),
    )
