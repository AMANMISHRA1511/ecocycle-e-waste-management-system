import os
import re
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

TEST_DB = PROJECT_ROOT / 'test_ecocycle.db'
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ['ECO_DATABASE_URL'] = f'sqlite:///{TEST_DB.as_posix()}'
os.environ['ECO_BASE_URL'] = 'http://testserver'
os.environ['ECO_SECRET_KEY'] = 'test-secret-key'

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from app.main import app  # noqa: E402


def csrf(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, 'CSRF token was not rendered'
    return match.group(1)


def login(client: TestClient, email: str):
    response = client.get('/login')
    token = csrf(response.text)
    response = client.post(
        '/login',
        data={'csrf_token': token, 'email': email, 'password': 'Demo@123', 'next_url': ''},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_complete_pickup_lifecycle():
    with TestClient(app) as client:
        response = client.get('/register')
        token = csrf(response.text)
        response = client.post(
            '/register',
            data={
                'csrf_token': token,
                'name': 'Workflow Citizen',
                'phone': '9999999999',
                'email': 'workflow@example.com',
                'password': 'StrongPass123',
                'confirm_password': 'StrongPass123',
                'pincode': '401208',
                'address': 'Mumbai, Maharashtra',
            },
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert response.headers['location'] == '/citizen/dashboard'

        response = client.get('/citizen/pickups/new')
        token = csrf(response.text)
        image = Image.new('RGB', (50, 50), 'white')
        image_bytes = BytesIO()
        image.save(image_bytes, format='PNG')
        response = client.post(
            '/citizen/pickups/new',
            data={
                'csrf_token': token,
                'category': 'Phones & Tablets',
                'item_name': 'Workflow phone',
                'quantity': '1',
                'condition': 'Not working',
                'preferred_date': (date.today() + timedelta(days=2)).isoformat(),
                'estimated_weight': '0.5',
                'address': 'Mumbai, Maharashtra',
                'notes': 'Automated workflow test',
            },
            files={'item_image': ('phone.png', image_bytes.getvalue(), 'image/png')},
            follow_redirects=False,
        )
        assert response.status_code == 303
        pickup_id = response.headers['location'].split('/')[-2]
        assert pickup_id.startswith('EWM-')
        client.get('/logout')

        login(client, 'admin@ecocycle.local')
        response = client.get('/admin-portal')
        token = csrf(response.text)
        collector_match = re.search(r'<option value="(\d+)"[^>]*>EcoCycle Collector</option>', response.text)
        assert collector_match
        response = client.post(
            f'/admin-portal/pickups/{pickup_id}/update',
            data={
                'csrf_token': token,
                'status': 'assigned',
                'collector_id': collector_match.group(1),
                'note': 'Assigned by workflow test',
            },
            follow_redirects=False,
        )
        assert response.status_code == 303
        client.get('/logout')

        login(client, 'collector@ecocycle.local')
        response = client.get('/collector-portal')
        assert pickup_id in response.text
        token = csrf(response.text)
        response = client.post(
            f'/collector-portal/pickups/{pickup_id}/collect',
            data={'csrf_token': token, 'actual_weight': '0.6', 'note': 'Collected safely'},
            follow_redirects=False,
        )
        assert response.status_code == 303
        client.get('/logout')

        login(client, 'recycler@ecocycle.local')
        response = client.get('/recycler-portal')
        assert pickup_id in response.text
        token = csrf(response.text)
        response = client.post(
            f'/recycler-portal/pickups/{pickup_id}/process',
            data={'csrf_token': token, 'action': 'recycled', 'note': 'Materials recovered'},
            follow_redirects=False,
        )
        assert response.status_code == 303

        response = client.get(f'/api/pickups/{pickup_id}')
        record = response.json()
        assert record['status'] == 'recycled'
        assert record['reward_points'] > 0
        assert record['co2_saved'] > 0
        assert len(record['history']) == 4
