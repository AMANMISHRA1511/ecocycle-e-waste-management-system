from __future__ import annotations
from datetime import datetime
from pathlib import Path
import json
import os
import secrets
import uuid
import qrcode
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .models import Notification, Pickup, StatusHistory, User

STATUS_LABELS = {
    'submitted': 'Request submitted',
    'confirmed': 'Pickup confirmed',
    'assigned': 'Collector assigned',
    'collected': 'Collected',
    'facility': 'At recycling facility',
    'recycled': 'Recycled',
    'rejected': 'Rejected',
}
STATUS_ORDER = ['submitted', 'confirmed', 'assigned', 'collected', 'facility', 'recycled']

def new_pickup_id() -> str:
    date_part = datetime.now().strftime('%Y%m%d')
    return f'EWM-{date_part}-{secrets.randbelow(9000) + 1000}'

def unique_pickup_id(db: Session) -> str:
    while True:
        value = new_pickup_id()
        exists = db.scalar(select(Pickup.id).where(Pickup.pickup_id == value))
        if not exists:
            return value

def save_upload(file_bytes: bytes, original_name: str, content_type: str | None, upload_dir: Path) -> str:
    allowed = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}
    suffix = allowed.get(content_type or '')
    if not suffix:
        suffix = Path(original_name or '').suffix.lower()
        if suffix not in {'.jpg', '.jpeg', '.png', '.webp'}:
            raise ValueError('Only JPG, PNG and WEBP images are allowed.')
        if suffix == '.jpeg':
            suffix = '.jpg'
    if len(file_bytes) > 5 * 1024 * 1024:
        raise ValueError('Image must be smaller than 5 MB.')
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = f'{uuid.uuid4().hex}{suffix}'
    (upload_dir / filename).write_bytes(file_bytes)
    return f'uploads/{filename}'

def generate_qr(pickup: Pickup, qr_dir: Path, base_url: str) -> str:
    qr_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        'platform': 'EcoCycle',
        'pickup_id': pickup.pickup_id,
        'item': pickup.item_name,
        'status': pickup.status,
        'verify_url': f"{base_url.rstrip('/')}/verify/{pickup.pickup_id}",
    }
    qr = qrcode.QRCode(version=4, box_size=9, border=4)
    qr.add_data(json.dumps(payload, ensure_ascii=False))
    qr.make(fit=True)
    image = qr.make_image(fill_color='#075f4f', back_color='white')
    filename = f'{pickup.pickup_id}.png'
    image.save(qr_dir / filename)
    return f'qrcodes/{filename}'

def add_history(db: Session, pickup: Pickup, status: str, note: str, user: User | None):
    db.add(StatusHistory(pickup_id=pickup.id, status=status, note=note or '', changed_by_id=user.id if user else None))

def notify(db: Session, user_id: int, title: str, message: str):
    db.add(Notification(user_id=user_id, title=title, message=message))

def calculate_rewards(pickup: Pickup):
    weight = pickup.actual_weight or pickup.estimated_weight or 0
    pickup.reward_points = 20 + round(weight * 5)
    pickup.co2_saved = round(weight * 3.4, 2)

def get_workload_collector(db: Session) -> User | None:
    collectors = db.scalars(select(User).where(User.role == 'collector', User.is_active.is_(True))).all()
    if not collectors:
        return None
    def workload(user: User):
        return db.scalar(select(func.count(Pickup.id)).where(Pickup.collector_id == user.id, Pickup.status.in_(['assigned', 'confirmed']))) or 0
    return min(collectors, key=workload)
