# PetBazaar

A full-featured web marketplace for listing, searching, and adopting dogs and cats across India. Sellers post pets with photos and location; buyers discover nearby listings, chat with sellers, and save favourites.

---

## Features

| Category | Details |
|---|---|
| Authentication | Email/password registration, Google OAuth 2.0, session management |
| Pet Listings | Create, edit, delete listings with up to 5 photos per pet |
| Search & Filter | Filter by pincode, pet type, gender, listing type, price range |
| Nearby Search | GPS-based search using Haversine formula (within 50 km) |
| Messaging | Real-time buyer ↔ seller chat per listing |
| Favourites | Save and manage favourite listings |
| Password Reset | Secure token-based email recovery (valid 1 hour) |
| Admin Panel | Manage all listings, users, reports; block/unblock users |
| Auto-Expiry | Listings automatically removed after 20 days |

---

## Tech Stack

- **Backend:** Python 3.11, Flask
- **Database:** MySQL 8.0
- **Frontend:** Bootstrap 5, Vanilla JS
- **Auth:** Flask sessions, Authlib (Google OAuth 2.0)
- **Email:** Flask-Mail (SMTP)
- **Scheduler:** APScheduler (background jobs)
- **Container:** Docker, Docker Compose

---

## Quick Start (Docker)

**Prerequisites:** Docker and Docker Compose installed.

```bash
# 1. Clone the repository
git clone <repository-url>
cd pet-marketplace

# 2. Configure environment
cp .env.sample .env
# Open .env and fill in your values (see Environment Variables below)

# 3. Build and run
docker compose up --build
```

The app will be available at **http://localhost:5000**

Database schema is auto-initialised on first run. Uploaded images and database data are persisted in named Docker volumes.

---

## Environment Variables

Copy `.env.sample` to `.env` and fill in the following:

| Variable | Description |
|---|---|
| `SECRET_KEY` | Flask session secret key (use a long random string) |
| `DB_HOST` | MySQL host (`db` when using Docker Compose) |
| `DB_USER` | MySQL username |
| `DB_PASSWORD` | MySQL password |
| `DB_NAME` | MySQL database name |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID (from Google Cloud Console) |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret |
| `MAIL_SERVER` | SMTP server (e.g. `smtp.gmail.com`) |
| `MAIL_PORT` | SMTP port (e.g. `587`) |
| `MAIL_USE_TLS` | `true` or `false` |
| `MAIL_USERNAME` | SMTP login email |
| `MAIL_PASSWORD` | SMTP app password |
| `MAIL_DEFAULT_SENDER` | From address for outgoing emails |

> **Note:** Password reset emails require a configured SMTP account. In development, if SMTP is not set up, the reset link is shown directly in a flash message.

---

## Local Development (without Docker)

```bash
# 1. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.sample .env
# Edit .env — set DB_HOST=localhost and your MySQL credentials

# 4. Create the database and schema
mysql -u root -p < database.sql

# 5. (Optional) Create an admin user
python create_admin.py

# 6. Run the development server
python app.py
```

Visit **http://localhost:5000**

---

## Project Structure

```
pet-marketplace/
├── app.py                  # Application entry point and all route handlers
├── create_admin.py         # One-time script to create an admin user
├── database.sql            # MySQL schema (tables + indexes)
├── requirements.txt        # Python dependencies
├── Dockerfile              # Container build instructions
├── docker-compose.yml      # Multi-container orchestration (app + MySQL)
├── .env.sample             # Environment variable template
├── static/
│   ├── css/style.css       # Custom styles
│   ├── js/main.js          # Client-side helpers
│   ├── js/location_picker.js
│   └── uploads/            # Uploaded pet images
└── templates/              # Jinja2 HTML templates
```

---

## License

MIT
