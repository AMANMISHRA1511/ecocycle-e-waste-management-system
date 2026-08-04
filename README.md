# EcoCycle Full-Stack E-Waste Management System

This is the corrected combined project. The professional frontend pages and the backend are in the same FastAPI application and use one SQLite database.

## Technology stack

- FastAPI backend
- SQLAlchemy ORM
- SQLite database for local use
- Jinja2 multi-page frontend
- HTML, CSS and JavaScript
- Secure PBKDF2 password hashing
- Signed cookie sessions
- CSRF protection on write forms
- Backend image upload handling
- Backend QR PNG generation
- REST API and Swagger documentation
- Pytest end-to-end workflow test
- Docker and Render deployment files

## Portals

### Citizen Portal
- Registration and login
- Citizen dashboard
- Schedule an e-waste pickup
- Upload a device image
- Automatic unique pickup ID
- Server-generated QR code
- Pickup history and public verification
- Notifications
- Rewards and CO2 impact
- Profile update

### Administrator Portal
- View all pickup requests
- Confirm, assign or reject requests
- Assign a collector manually
- Automatic least-workload collector assignment
- Add status notes
- Notify citizens of status changes

### Collector Portal
- View assigned pickups
- See citizen contact and address
- Record verified collection weight
- Mark an item as collected
- Add collection notes

### Recycler Portal
- View collected items
- Record facility intake
- Complete recycling
- Generate citizen reward points
- Calculate estimated CO2 savings
- Notify the citizen

## Public functions

- Public pickup tracking
- QR verification page
- JSON tracking API
- Interactive API docs at `/docs`
- Health endpoint at `/health`
- Contact enquiries saved in the database

## Project structure

```text
EcoCycle_Fullstack_FastAPI/
├── app/
│   ├── main.py
│   ├── models.py
│   ├── database.py
│   ├── security.py
│   ├── services.py
│   └── seed.py
├── templates/
├── static/
│   ├── css/style.css
│   ├── js/app.js
│   └── images/
├── media/
│   ├── uploads/
│   └── qrcodes/
├── tests/test_workflow.py
├── ecocycle.db
├── run.py
├── seed_demo.py
├── requirements.txt
├── Dockerfile
├── render.yaml
└── start_windows.bat
```

## Run on Windows

1. Extract the ZIP.
2. Open the project folder.
3. Double-click `start_windows.bat`.
4. The browser opens at `http://127.0.0.1:8000`.

Manual commands:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed_demo.py
python run.py
```

## Demo accounts

All accounts use this password:

```text
Demo@123
```

| Role | Email |
|---|---|
| Citizen | citizen@ecocycle.local |
| Administrator | admin@ecocycle.local |
| Collector | collector@ecocycle.local |
| Recycler | recycler@ecocycle.local |

## Run tests

```powershell
pytest -q
```

The automated test covers:

```text
Citizen registration
→ pickup creation with image
→ QR generation
→ admin assignment
→ collector verification
→ recycler completion
→ rewards and CO2 calculation
→ JSON API verification
```

## Production notes

Before real deployment:

- Change `ECO_SECRET_KEY`.
- Use HTTPS and set `ECO_SESSION_HTTPS_ONLY=true`.
- Replace SQLite with PostgreSQL for concurrent production use.
- Use cloud object storage for uploaded images and QR files.
- Add email, SMS or WhatsApp notifications.
- Use an authorized e-waste recycler and applicable compliance procedures.
