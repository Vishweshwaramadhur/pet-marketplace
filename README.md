# 🐾 PetBazaar – Dogs & Cats Marketplace

A web app where sellers list dogs & cats for sale or free adoption, and buyers search by pincode.

## Tech Stack
- **Backend:** Python / Flask
- **Database:** MySQL
- **Frontend:** Bootstrap 5

## Setup

```bash
# 1. Install dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 2. Configure environment
cp .env.sample .env
# Edit .env with your DB credentials

# 3. Create database & import schema
mysql -u root -p -e "CREATE DATABASE pet_marketplace;"
mysql -u root -p pet_marketplace < database.sql

# 4. Create admin user
python create_admin.py

# 5. Run
flask run
```

Visit: `http://127.0.0.1:5000`

## Features
- User registration & login
- Upload pets with up to 5 photos
- Search by pincode / pincode range
- Filter by type, gender, price
- Favorites, reports, admin panel
- Auto-deletes listings after 20 days
