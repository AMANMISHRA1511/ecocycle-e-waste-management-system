from __future__ import annotations
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
import os
from typing import Annotated
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload
from starlette.middleware.sessions import SessionMiddleware

from .database import get_db, init_db
from .models import ContactMessage, Notification, Pickup, StatusHistory, User
from .security import get_csrf_token, hash_password, verify_csrf, verify_password
from .seed import seed_demo_data
from .services import (
    STATUS_LABELS, STATUS_ORDER, add_history, calculate_rewards, generate_qr,
    get_workload_collector, notify, save_upload, unique_pickup_id,
)

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = Jinja2Templates(directory=str(ROOT / 'templates'))
MEDIA_ROOT = ROOT / 'media'
UPLOAD_DIR = MEDIA_ROOT / 'uploads'
QR_DIR = MEDIA_ROOT / 'qrcodes'
BASE_URL = os.getenv('ECO_BASE_URL', 'http://127.0.0.1:8000')

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_demo_data()
    yield

app = FastAPI(title='EcoCycle Full-Stack E-Waste Portal', version='1.0.0', lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv('ECO_SECRET_KEY', 'development-secret-change-me'),
    https_only=os.getenv('ECO_SESSION_HTTPS_ONLY', 'false').lower() == 'true',
    same_site='lax',
    max_age=60 * 60 * 24 * 7,
)
app.mount('/static', StaticFiles(directory=str(ROOT / 'static')), name='static')
app.mount('/media', StaticFiles(directory=str(MEDIA_ROOT)), name='media')

TEMPLATES.env.globals['status_labels'] = STATUS_LABELS
TEMPLATES.env.globals['status_order'] = STATUS_ORDER

def current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get('user_id')
    if not user_id:
        return None
    return db.get(User, int(user_id))

def flash(request: Request, message: str, category: str = 'success'):
    request.session['flash'] = {'message': message, 'category': category}

def render(request: Request, db: Session, template: str, context: dict | None = None, status_code: int = 200):
    data = dict(context or {})
    data.update({
        'request': request,
        'user': current_user(request, db),
        'csrf_token': get_csrf_token(request),
        'flash': request.session.pop('flash', None),
    })
    return TEMPLATES.TemplateResponse(request=request, name=template, context=data, status_code=status_code)

def auth_or_redirect(request: Request, db: Session, roles: set[str] | None = None):
    user = current_user(request, db)
    if not user:
        return None, RedirectResponse('/login?next=' + request.url.path, status_code=303)
    if roles and user.role not in roles:
        return None, RedirectResponse('/dashboard', status_code=303)
    return user, None

def role_home(role: str) -> str:
    return {
        'admin': '/admin-portal',
        'collector': '/collector-portal',
        'recycler': '/recycler-portal',
        'citizen': '/citizen/dashboard',
    }.get(role, '/')

@app.get('/health')
def health():
    return {'status': 'ok', 'service': 'EcoCycle'}

@app.get('/', response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    stats = {
        'pickups': db.scalar(select(func.count(Pickup.id))) or 0,
        'recycled': db.scalar(select(func.count(Pickup.id)).where(Pickup.status == 'recycled')) or 0,
        'weight': db.scalar(select(func.coalesce(func.sum(Pickup.actual_weight), 0)).where(Pickup.status == 'recycled')) or 0,
        'citizens': db.scalar(select(func.count(User.id)).where(User.role == 'citizen')) or 0,
    }
    return render(request, db, 'home.html', {'stats': stats})

@app.get('/how-it-works', response_class=HTMLResponse)
def how_it_works(request: Request, db: Session = Depends(get_db)):
    return render(request, db, 'how_it_works.html')

@app.get('/about', response_class=HTMLResponse)
def about(request: Request, db: Session = Depends(get_db)):
    return render(request, db, 'about.html')

@app.get('/contact', response_class=HTMLResponse)
def contact_get(request: Request, db: Session = Depends(get_db)):
    return render(request, db, 'contact.html')

@app.post('/contact')
def contact_post(
    request: Request,
    csrf_token: Annotated[str, Form()], name: Annotated[str, Form()], email: Annotated[str, Form()],
    phone: Annotated[str, Form()], subject: Annotated[str, Form()], message: Annotated[str, Form()],
    db: Session = Depends(get_db),
):
    if not verify_csrf(request, csrf_token):
        raise HTTPException(403, 'Invalid CSRF token')
    db.add(ContactMessage(name=name.strip(), email=email.strip().lower(), phone=phone.strip(), subject=subject.strip(), message=message.strip()))
    db.commit()
    flash(request, 'Your enquiry was submitted successfully.')
    return RedirectResponse('/contact', status_code=303)

@app.get('/register', response_class=HTMLResponse)
def register_get(request: Request, db: Session = Depends(get_db)):
    if current_user(request, db):
        return RedirectResponse('/dashboard', status_code=303)
    return render(request, db, 'register.html')

@app.post('/register')
def register_post(
    request: Request,
    csrf_token: Annotated[str, Form()], name: Annotated[str, Form()], phone: Annotated[str, Form()],
    email: Annotated[str, Form()], password: Annotated[str, Form()], confirm_password: Annotated[str, Form()],
    pincode: Annotated[str, Form()], address: Annotated[str, Form()],
    db: Session = Depends(get_db),
):
    if not verify_csrf(request, csrf_token):
        raise HTTPException(403, 'Invalid CSRF token')
    email = email.strip().lower()
    values = {'name': name, 'phone': phone, 'email': email, 'pincode': pincode, 'address': address}
    if password != confirm_password:
        return render(request, db, 'register.html', {'error': 'Passwords do not match.', 'values': values}, 400)
    if len(password) < 8:
        return render(request, db, 'register.html', {'error': 'Password must contain at least 8 characters.', 'values': values}, 400)
    if db.scalar(select(User).where(User.email == email)):
        return render(request, db, 'register.html', {'error': 'An account with this email already exists.', 'values': values}, 400)
    if not phone.isdigit() or len(phone) != 10 or not pincode.isdigit() or len(pincode) != 6:
        return render(request, db, 'register.html', {'error': 'Enter a valid 10-digit mobile number and 6-digit pincode.', 'values': values}, 400)
    user = User(name=name.strip(), email=email, phone=phone, pincode=pincode, address=address.strip(), password_hash=hash_password(password), role='citizen')
    db.add(user)
    db.commit()
    db.refresh(user)
    request.session.clear()
    request.session['user_id'] = user.id
    get_csrf_token(request)
    flash(request, 'Registration completed. Welcome to your Citizen Dashboard.')
    return RedirectResponse('/citizen/dashboard', status_code=303)

@app.get('/login', response_class=HTMLResponse)
def login_get(request: Request, db: Session = Depends(get_db)):
    if current_user(request, db):
        return RedirectResponse('/dashboard', status_code=303)
    return render(request, db, 'login.html', {'next_url': request.query_params.get('next', '')})

@app.post('/login')
def login_post(
    request: Request, csrf_token: Annotated[str, Form()], email: Annotated[str, Form()],
    password: Annotated[str, Form()], next_url: Annotated[str, Form()] = '', db: Session = Depends(get_db),
):
    if not verify_csrf(request, csrf_token):
        raise HTTPException(403, 'Invalid CSRF token')
    user = db.scalar(select(User).where(User.email == email.strip().lower(), User.is_active.is_(True)))
    if not user or not verify_password(password, user.password_hash):
        return render(request, db, 'login.html', {'error': 'Incorrect email address or password.', 'email': email, 'next_url': next_url}, 401)
    request.session.clear()
    request.session['user_id'] = user.id
    get_csrf_token(request)
    destination = next_url if next_url.startswith('/') and not next_url.startswith('//') else role_home(user.role)
    flash(request, f'Welcome back, {user.name}.')
    return RedirectResponse(destination, status_code=303)

@app.get('/logout')
def logout(request: Request):
    request.session.clear()
    return RedirectResponse('/login', status_code=303)

@app.get('/dashboard')
def dashboard_dispatch(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return RedirectResponse('/login', status_code=303)
    return RedirectResponse(role_home(user.role), status_code=303)

@app.get('/citizen/dashboard', response_class=HTMLResponse)
def citizen_dashboard(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    pickups = db.scalars(select(Pickup).where(Pickup.citizen_id == user.id).order_by(Pickup.created_at.desc())).all()
    points = sum(p.reward_points for p in pickups)
    co2 = sum(p.co2_saved for p in pickups)
    notifications = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(5)).all()
    return render(request, db, 'citizen_dashboard.html', {'pickups': pickups[:3], 'pickup_count': len(pickups), 'points': points, 'co2': co2, 'notifications': notifications})

@app.get('/citizen/pickups/new', response_class=HTMLResponse)
def pickup_new_get(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    return render(request, db, 'pickup_form.html', {'min_date': date.today().isoformat()})

@app.post('/citizen/pickups/new')
async def pickup_new_post(
    request: Request, csrf_token: Annotated[str, Form()], category: Annotated[str, Form()],
    item_name: Annotated[str, Form()], quantity: Annotated[int, Form()], condition: Annotated[str, Form()],
    preferred_date: Annotated[str, Form()], estimated_weight: Annotated[float, Form()], address: Annotated[str, Form()],
    notes: Annotated[str, Form()] = '', item_image: UploadFile | None = File(default=None), db: Session = Depends(get_db),
):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    if not verify_csrf(request, csrf_token):
        raise HTTPException(403, 'Invalid CSRF token')
    try:
        requested_date = date.fromisoformat(preferred_date)
    except ValueError:
        flash(request, 'Select a valid pickup date.', 'error')
        return RedirectResponse('/citizen/pickups/new', status_code=303)
    if requested_date < date.today() or quantity < 1 or estimated_weight <= 0:
        flash(request, 'Quantity, weight and pickup date are invalid.', 'error')
        return RedirectResponse('/citizen/pickups/new', status_code=303)
    image_path = None
    if item_image and item_image.filename:
        try:
            content = await item_image.read()
            image_path = save_upload(content, item_image.filename, item_image.content_type, UPLOAD_DIR)
        except ValueError as exc:
            flash(request, str(exc), 'error')
            return RedirectResponse('/citizen/pickups/new', status_code=303)
    pickup = Pickup(
        pickup_id=unique_pickup_id(db), citizen_id=user.id, category=category, item_name=item_name.strip(),
        quantity=quantity, condition=condition, preferred_date=requested_date, estimated_weight=estimated_weight,
        address=address.strip(), notes=notes.strip(), item_image=image_path, status='submitted',
    )
    db.add(pickup)
    db.flush()
    pickup.qr_image = generate_qr(pickup, QR_DIR, BASE_URL)
    add_history(db, pickup, 'submitted', 'Citizen submitted the pickup request.', user)
    notify(db, user.id, 'Pickup request created', f'{pickup.pickup_id} was created successfully.')
    db.commit()
    return RedirectResponse(f'/citizen/pickups/{pickup.pickup_id}/success', status_code=303)

@app.get('/citizen/pickups/{pickup_id}/success', response_class=HTMLResponse)
def pickup_success(pickup_id: str, request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    pickup = db.scalar(select(Pickup).where(Pickup.pickup_id == pickup_id, Pickup.citizen_id == user.id))
    if not pickup: raise HTTPException(404, 'Pickup not found')
    return render(request, db, 'pickup_success.html', {'pickup': pickup})

@app.get('/citizen/pickups', response_class=HTMLResponse)
def citizen_pickups(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    pickups = db.scalars(select(Pickup).where(Pickup.citizen_id == user.id).options(selectinload(Pickup.histories)).order_by(Pickup.created_at.desc())).all()
    return render(request, db, 'citizen_pickups.html', {'pickups': pickups})

@app.get('/citizen/rewards', response_class=HTMLResponse)
def citizen_rewards(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    pickups = db.scalars(select(Pickup).where(Pickup.citizen_id == user.id)).all()
    weight = sum((p.actual_weight or p.estimated_weight or 0) for p in pickups if p.status == 'recycled')
    return render(request, db, 'rewards.html', {'points': sum(p.reward_points for p in pickups), 'weight': weight, 'co2': sum(p.co2_saved for p in pickups)})

@app.get('/citizen/profile', response_class=HTMLResponse)
def profile_get(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    return render(request, db, 'profile.html')

@app.post('/citizen/profile')
def profile_post(
    request: Request, csrf_token: Annotated[str, Form()], name: Annotated[str, Form()], phone: Annotated[str, Form()],
    pincode: Annotated[str, Form()], address: Annotated[str, Form()], db: Session = Depends(get_db),
):
    user, redirect = auth_or_redirect(request, db, {'citizen'})
    if redirect: return redirect
    if not verify_csrf(request, csrf_token): raise HTTPException(403, 'Invalid CSRF token')
    if not phone.isdigit() or len(phone) != 10 or not pincode.isdigit() or len(pincode) != 6:
        flash(request, 'Enter a valid mobile number and pincode.', 'error')
        return RedirectResponse('/citizen/profile', status_code=303)
    user.name, user.phone, user.pincode, user.address = name.strip(), phone, pincode, address.strip()
    db.commit()
    flash(request, 'Profile updated successfully.')
    return RedirectResponse('/citizen/profile', status_code=303)

@app.get('/track', response_class=HTMLResponse)
def track(request: Request, pickup_id: str = '', db: Session = Depends(get_db)):
    pickup = None
    if pickup_id:
        pickup = db.scalar(select(Pickup).where(Pickup.pickup_id == pickup_id.strip().upper()).options(selectinload(Pickup.histories)))
    return render(request, db, 'track.html', {'pickup': pickup, 'searched': bool(pickup_id), 'query': pickup_id})

@app.get('/verify/{pickup_id}', response_class=HTMLResponse)
def verify_pickup(pickup_id: str, request: Request, db: Session = Depends(get_db)):
    pickup = db.scalar(select(Pickup).where(Pickup.pickup_id == pickup_id).options(selectinload(Pickup.histories), selectinload(Pickup.citizen)))
    if not pickup: raise HTTPException(404, 'Pickup not found')
    return render(request, db, 'verify.html', {'pickup': pickup})

@app.get('/api/pickups/{pickup_id}')
def pickup_api(pickup_id: str, db: Session = Depends(get_db)):
    pickup = db.scalar(select(Pickup).where(Pickup.pickup_id == pickup_id).options(selectinload(Pickup.histories)))
    if not pickup: raise HTTPException(404, 'Pickup not found')
    return {
        'pickup_id': pickup.pickup_id, 'category': pickup.category, 'item_name': pickup.item_name,
        'quantity': pickup.quantity, 'status': pickup.status, 'status_label': STATUS_LABELS[pickup.status],
        'preferred_date': pickup.preferred_date.isoformat(), 'reward_points': pickup.reward_points,
        'co2_saved': pickup.co2_saved,
        'history': [{'status': h.status, 'note': h.note, 'created_at': h.created_at.isoformat()} for h in sorted(pickup.histories, key=lambda x: x.created_at)],
    }

@app.get('/admin-portal', response_class=HTMLResponse)
def admin_portal(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'admin'})
    if redirect: return redirect
    pickups = db.scalars(select(Pickup).options(selectinload(Pickup.citizen), selectinload(Pickup.collector)).order_by(Pickup.created_at.desc())).all()
    collectors = db.scalars(select(User).where(User.role == 'collector', User.is_active.is_(True))).all()
    messages = db.scalars(select(ContactMessage).order_by(ContactMessage.created_at.desc()).limit(10)).all()
    counts = {status: db.scalar(select(func.count(Pickup.id)).where(Pickup.status == status)) or 0 for status in STATUS_LABELS}
    return render(request, db, 'admin_portal.html', {'pickups': pickups, 'collectors': collectors, 'counts': counts, 'messages': messages})

@app.post('/admin-portal/pickups/{pickup_id}/update')
def admin_update_pickup(
    pickup_id: str, request: Request, csrf_token: Annotated[str, Form()], status: Annotated[str, Form()],
    collector_id: Annotated[str, Form()] = '', note: Annotated[str, Form()] = '', db: Session = Depends(get_db),
):
    user, redirect = auth_or_redirect(request, db, {'admin'})
    if redirect: return redirect
    if not verify_csrf(request, csrf_token): raise HTTPException(403, 'Invalid CSRF token')
    pickup = db.scalar(select(Pickup).where(Pickup.pickup_id == pickup_id))
    if not pickup: raise HTTPException(404, 'Pickup not found')
    if status not in STATUS_LABELS: raise HTTPException(400, 'Invalid status')
    if collector_id:
        collector = db.get(User, int(collector_id))
        if not collector or collector.role != 'collector': raise HTTPException(400, 'Invalid collector')
        pickup.collector_id = collector.id
    elif status == 'assigned' and not pickup.collector_id:
        collector = get_workload_collector(db)
        if collector: pickup.collector_id = collector.id
    if status == 'assigned' and not pickup.collector_id:
        flash(request, 'Create a collector account before assigning this pickup.', 'error')
        return RedirectResponse('/admin-portal', status_code=303)
    pickup.status = status
    add_history(db, pickup, status, note or f'Admin changed status to {STATUS_LABELS[status]}.', user)
    notify(db, pickup.citizen_id, 'Pickup status updated', f'{pickup.pickup_id}: {STATUS_LABELS[status]}')
    db.commit()
    flash(request, f'{pickup.pickup_id} updated successfully.')
    return RedirectResponse('/admin-portal', status_code=303)

@app.get('/collector-portal', response_class=HTMLResponse)
def collector_portal(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'collector'})
    if redirect: return redirect
    pickups = db.scalars(select(Pickup).where(Pickup.collector_id == user.id).options(selectinload(Pickup.citizen)).order_by(Pickup.preferred_date)).all()
    return render(request, db, 'collector_portal.html', {'pickups': pickups})

@app.post('/collector-portal/pickups/{pickup_id}/collect')
def collector_collect(
    pickup_id: str, request: Request, csrf_token: Annotated[str, Form()], actual_weight: Annotated[float, Form()],
    note: Annotated[str, Form()] = '', db: Session = Depends(get_db),
):
    user, redirect = auth_or_redirect(request, db, {'collector'})
    if redirect: return redirect
    if not verify_csrf(request, csrf_token): raise HTTPException(403, 'Invalid CSRF token')
    pickup = db.scalar(select(Pickup).where(Pickup.pickup_id == pickup_id, Pickup.collector_id == user.id))
    if not pickup: raise HTTPException(404, 'Assigned pickup not found')
    if actual_weight <= 0: raise HTTPException(400, 'Weight must be positive')
    pickup.actual_weight = actual_weight
    pickup.status = 'collected'
    add_history(db, pickup, 'collected', note or 'Collector verified and collected the e-waste.', user)
    notify(db, pickup.citizen_id, 'E-waste collected', f'{pickup.pickup_id} was collected successfully.')
    db.commit()
    flash(request, f'{pickup.pickup_id} marked as collected.')
    return RedirectResponse('/collector-portal', status_code=303)

@app.get('/recycler-portal', response_class=HTMLResponse)
def recycler_portal(request: Request, db: Session = Depends(get_db)):
    user, redirect = auth_or_redirect(request, db, {'recycler'})
    if redirect: return redirect
    pickups = db.scalars(select(Pickup).where(Pickup.status.in_(['collected', 'facility', 'recycled'])).options(selectinload(Pickup.citizen)).order_by(Pickup.updated_at.desc())).all()
    return render(request, db, 'recycler_portal.html', {'pickups': pickups})

@app.post('/recycler-portal/pickups/{pickup_id}/process')
def recycler_process(
    pickup_id: str, request: Request, csrf_token: Annotated[str, Form()], action: Annotated[str, Form()],
    note: Annotated[str, Form()] = '', db: Session = Depends(get_db),
):
    user, redirect = auth_or_redirect(request, db, {'recycler'})
    if redirect: return redirect
    if not verify_csrf(request, csrf_token): raise HTTPException(403, 'Invalid CSRF token')
    pickup = db.scalar(select(Pickup).where(Pickup.pickup_id == pickup_id))
    if not pickup: raise HTTPException(404, 'Pickup not found')
    if action not in {'facility', 'recycled'}: raise HTTPException(400, 'Invalid action')
    pickup.recycler_id = user.id
    pickup.status = action
    if action == 'recycled':
        calculate_rewards(pickup)
        message = f'{pickup.pickup_id} was recycled. You earned {pickup.reward_points} points.'
    else:
        message = f'{pickup.pickup_id} reached the recycling facility.'
    add_history(db, pickup, action, note or STATUS_LABELS[action], user)
    notify(db, pickup.citizen_id, 'Recycling update', message)
    db.commit()
    flash(request, message)
    return RedirectResponse('/recycler-portal', status_code=303)
