# ClinicDesk

ClinicDesk is a clinic appointment booking application built with Django. It is a practice project developed during my Django internship to understand backend development, database management, authentication, and software development workflows.

## Technologies Used

- Python
- Django 5.2
- SQLite
- Git and GitHub

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/YOUR-USERNAME/clinicdesk.git
cd clinicdesk
```

### 2. Create and activate a virtual environment

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\activate
```

**Linux/macOS:**

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
uv pip install -r requirements.txt
```

### 4. Apply database migrations

```bash
uv run manage.py migrate
```

### 5. Start the development server

```bash
uv run manage.py runserver
```

Open http://127.0.0.1:8000/ in your browser.

