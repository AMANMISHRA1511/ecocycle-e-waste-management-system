from datetime import date, timedelta
from sqlalchemy import select
from .database import SessionLocal, init_db
from .models import Pickup, StatusHistory, User
from .security import hash_password
from .services import generate_qr, unique_pickup_id
from pathlib import Path
import os

DEMO_PASSWORD = 'Demo@123'

def seed_demo_data():
    init_db()
    db = SessionLocal()
    try:
        accounts = [
            ('EcoCycle Administrator', 'admin@ecocycle.local', 'admin'),
            ('EcoCycle Collector', 'collector@ecocycle.local', 'collector'),
            ('EcoCycle Recycler', 'recycler@ecocycle.local', 'recycler'),
            ('Demo Citizen', 'citizen@ecocycle.local', 'citizen'),
        ]
        users = {}
        for name, email, role in accounts:
            user = db.scalar(select(User).where(User.email == email))
            if not user:
                user = User(
                    name=name, email=email, password_hash=hash_password(DEMO_PASSWORD),
                    phone='9876543210', pincode='401208',
                    address='Naigaon East, Mumbai, Maharashtra', role=role,
                )
                db.add(user)
                db.flush()
            users[role] = user

        existing = db.scalar(select(Pickup).where(Pickup.citizen_id == users['citizen'].id))
        if not existing:
            pickup = Pickup(
                pickup_id=unique_pickup_id(db), citizen_id=users['citizen'].id,
                collector_id=users['collector'].id, category='Computers & Laptops',
                item_name='Demo laptop', quantity=1, condition='Not working',
                preferred_date=date.today() + timedelta(days=2), estimated_weight=2.2,
                address=users['citizen'].address, notes='Seeded demonstration request', status='assigned',
            )
            db.add(pickup)
            db.flush()
            base_url = os.getenv('ECO_BASE_URL', 'http://127.0.0.1:8000')
            pickup.qr_image = generate_qr(pickup, Path('media/qrcodes'), base_url)
            db.add(StatusHistory(pickup_id=pickup.id, status='submitted', note='Demo request created', changed_by_id=users['citizen'].id))
            db.add(StatusHistory(pickup_id=pickup.id, status='assigned', note='Assigned to demo collector', changed_by_id=users['admin'].id))
        db.commit()
    finally:
        db.close()

if __name__ == '__main__':
    seed_demo_data()
    print('Demo users and sample data are ready.')
