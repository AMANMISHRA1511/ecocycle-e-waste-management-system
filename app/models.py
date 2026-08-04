from __future__ import annotations
from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(400))
    phone: Mapped[str] = mapped_column(String(20), default='')
    pincode: Mapped[str] = mapped_column(String(12), default='')
    address: Mapped[str] = mapped_column(Text, default='')
    role: Mapped[str] = mapped_column(String(20), default='citizen', index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    citizen_pickups: Mapped[list['Pickup']] = relationship(
        foreign_keys='Pickup.citizen_id', back_populates='citizen', cascade='all, delete-orphan'
    )
    assigned_pickups: Mapped[list['Pickup']] = relationship(
        foreign_keys='Pickup.collector_id', back_populates='collector'
    )
    recycled_pickups: Mapped[list['Pickup']] = relationship(
        foreign_keys='Pickup.recycler_id', back_populates='recycler'
    )

class Pickup(Base):
    __tablename__ = 'pickups'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pickup_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    citizen_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    collector_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    recycler_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    category: Mapped[str] = mapped_column(String(80))
    item_name: Mapped[str] = mapped_column(String(160))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    condition: Mapped[str] = mapped_column(String(80))
    preferred_date: Mapped[date] = mapped_column(Date)
    estimated_weight: Mapped[float] = mapped_column(Float, default=1.0)
    actual_weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    address: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text, default='')
    item_image: Mapped[str | None] = mapped_column(String(260), nullable=True)
    qr_image: Mapped[str | None] = mapped_column(String(260), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default='submitted', index=True)
    reward_points: Mapped[int] = mapped_column(Integer, default=0)
    co2_saved: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    citizen: Mapped[User] = relationship(foreign_keys=[citizen_id], back_populates='citizen_pickups')
    collector: Mapped[User | None] = relationship(foreign_keys=[collector_id], back_populates='assigned_pickups')
    recycler: Mapped[User | None] = relationship(foreign_keys=[recycler_id], back_populates='recycled_pickups')
    histories: Mapped[list['StatusHistory']] = relationship(back_populates='pickup', cascade='all, delete-orphan')

class StatusHistory(Base):
    __tablename__ = 'status_history'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pickup_id: Mapped[int] = mapped_column(ForeignKey('pickups.id'))
    status: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default='')
    changed_by_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    pickup: Mapped[Pickup] = relationship(back_populates='histories')
    changed_by: Mapped[User | None] = relationship(foreign_keys=[changed_by_id])

class Notification(Base):
    __tablename__ = 'notifications'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    user: Mapped[User] = relationship()

class ContactMessage(Base):
    __tablename__ = 'contact_messages'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(180))
    phone: Mapped[str] = mapped_column(String(30), default='')
    subject: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
