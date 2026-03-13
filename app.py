"""
Pet Marketplace - Flask Application
====================================
A full-featured marketplace for selling/adopting dogs and cats.
Features: Auth, Pet Upload (multi-image), Search, Favorites,
          Reports, Admin Panel, APScheduler auto-delete (20 days).
"""

import os
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, g, abort, jsonify
)
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import mysql.connector
from dotenv import load_dotenv
from apscheduler.schedulers.background import BackgroundScheduler
from authlib.integrations.flask_client import OAuth

# ─── App Setup ───────────────────────────────────────────────────────────────

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')

# Google OAuth
oauth = OAuth(app)
google = oauth.register(
    name='google',
    client_id=os.getenv('GOOGLE_CLIENT_ID', ''),
    client_secret=os.getenv('GOOGLE_CLIENT_SECRET', ''),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'},
)

# Upload configuration
UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'uploads')
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png'}
MAX_IMAGES         = 5
NEARBY_RADIUS_KM   = 50

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024   # 16 MB max per request

# ─── Flask-Mail Configuration ─────────────────────────────────────────────────
app.config['MAIL_SERVER']         = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT']           = int(os.getenv('MAIL_PORT', 587))
app.config['MAIL_USE_TLS']        = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
app.config['MAIL_USERNAME']       = os.getenv('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD']       = os.getenv('MAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_DEFAULT_SENDER', os.getenv('MAIL_USERNAME', ''))
mail = Mail(app)


# ─── Database Helpers ────────────────────────────────────────────────────────

def get_db():
    """Return a per-request MySQL connection stored on Flask's g object."""
    if 'db' not in g:
        g.db = mysql.connector.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            user=os.getenv('DB_USER', 'root'),
            password=os.getenv('DB_PASSWORD', ''),
            database=os.getenv('DB_NAME', 'pet_marketplace'),
        )
    return g.db


@app.teardown_appcontext
def close_db(error):
    """Close DB connection at the end of each request."""
    db = g.pop('db', None)
    if db is not None and db.is_connected():
        db.close()


def get_cursor():
    """Return a dictionary cursor from the current request's connection."""
    return get_db().cursor(dictionary=True)


# ─── Utility Helpers ─────────────────────────────────────────────────────────

def allowed_file(filename):
    """Check that the uploaded file has an allowed extension."""
    return (
        '.' in filename
        and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def make_unique_filename(pet_id, original_filename):
    """Prefix filename with pet_id + timestamp to guarantee uniqueness."""
    safe = secure_filename(original_filename)
    stamp = datetime.now().strftime('%Y%m%d%H%M%S%f')
    return f"{pet_id}_{stamp}_{safe}"


def delete_pet_images_from_disk(pet_id, cur):
    """Delete all image files on disk for a given pet_id."""
    cur.execute(
        "SELECT image_filename FROM pet_images WHERE pet_id = %s", (pet_id,)
    )
    for row in cur.fetchall():
        path = os.path.join(UPLOAD_FOLDER, row['image_filename'])
        if os.path.exists(path):
            os.remove(path)


# ─── Auth Decorators ─────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in.', 'warning')
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated


# ─── APScheduler – Auto-delete pets older than 20 days ───────────────────────

def auto_delete_old_pets():
    """
    Background job that runs daily.
    Deletes pets created more than 20 days ago, along with their
    image files on disk and all related DB rows (cascade handles the rest).
    """
    try:
        # Open a fresh connection (outside Flask request context)
        conn = mysql.connector.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            user=os.getenv('DB_USER', 'root'),
            password=os.getenv('DB_PASSWORD', ''),
            database=os.getenv('DB_NAME', 'pet_marketplace'),
        )
        cur = conn.cursor(dictionary=True)
        cutoff = datetime.now() - timedelta(days=20)

        # Fetch image filenames before deleting
        cur.execute(
            """
            SELECT pi.image_filename
            FROM pet_images pi
            JOIN pets p ON p.id = pi.pet_id
            WHERE p.created_at < %s
            """,
            (cutoff,)
        )
        images = cur.fetchall()

        # Remove files from disk
        for img in images:
            path = os.path.join(UPLOAD_FOLDER, img['image_filename'])
            if os.path.exists(path):
                os.remove(path)

        # Delete pet records (FK cascade removes pet_images, favorites, reports)
        cur.execute("DELETE FROM pets WHERE created_at < %s", (cutoff,))
        conn.commit()
        deleted = cur.rowcount
        print(f"[Scheduler] Removed {deleted} expired pet listing(s).")

        cur.close()
        conn.close()
    except Exception as exc:
        print(f"[Scheduler] Error during auto-delete: {exc}")


# Start the background scheduler
scheduler = BackgroundScheduler()
scheduler.add_job(auto_delete_old_pets, 'interval', hours=24,
                  next_run_time=datetime.now())   # also runs once on startup
scheduler.start()


# ─── Google OAuth Routes ─────────────────────────────────────────────────────

@app.route('/auth/google')
def google_login():
    """Redirect user to Google OAuth consent screen."""
    if not os.getenv('GOOGLE_CLIENT_ID') or not os.getenv('GOOGLE_CLIENT_SECRET'):
        flash('Google login is not configured yet. Please use username/password login.', 'warning')
        return redirect(url_for('login'))
    redirect_uri = url_for('google_callback', _external=True)
    return google.authorize_redirect(redirect_uri)


@app.route('/auth/google/callback')
def google_callback():
    """Handle Google OAuth callback, create/login user."""
    try:
        token     = google.authorize_access_token()
        user_info = token.get('userinfo') or {}
    except Exception:
        flash('Google login failed. Please try again.', 'danger')
        return redirect(url_for('login'))

    google_id = user_info.get('sub', '')
    email     = user_info.get('email', '')
    gname     = user_info.get('name', email.split('@')[0] if email else 'user')

    if not google_id:
        flash('Could not retrieve Google account info.', 'danger')
        return redirect(url_for('login'))

    cur = get_cursor()
    # Try to find existing user by google_id
    cur.execute("SELECT * FROM users WHERE google_id = %s", (google_id,))
    user = cur.fetchone()

    if not user and email:
        # Try match by email
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        if user:
            get_db().cursor().execute(
                "UPDATE users SET google_id=%s WHERE id=%s", (google_id, user['id'])
            )
            get_db().commit()

    if not user:
        # Create new user from Google account
        username = gname.replace(' ', '_').lower()[:30]
        cur.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cur.fetchone():
            username = username + '_' + google_id[-4:]
        get_db().cursor().execute(
            "INSERT INTO users (username, password_hash, email, google_id) VALUES (%s,%s,%s,%s)",
            (username, '', email, google_id)
        )
        get_db().commit()
        cur.execute("SELECT * FROM users WHERE google_id = %s", (google_id,))
        user = cur.fetchone()

    if user.get('is_blocked'):
        flash('Your account has been blocked.', 'danger')
        return redirect(url_for('login'))

    session.clear()
    session['user_id'] = user['id']
    session['username'] = user['username']
    session['role']     = user['role']
    flash(f"Welcome, {user['username']}!", 'success')
    return redirect(url_for('dashboard'))


# ─── Auth Routes ─────────────────────────────────────────────────────────────

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip()
        confirm  = request.form.get('confirm', '').strip()

        # --- validation ---
        if not username or not email or not password:
            flash('Username, email and password are required.', 'danger')
            return render_template('register.html')
        if len(username) < 3:
            flash('Username must be at least 3 characters.', 'danger')
            return render_template('register.html')
        if '@' not in email or '.' not in email:
            flash('Please enter a valid email address.', 'danger')
            return render_template('register.html')
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return render_template('register.html')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        cur = get_cursor()
        cur.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cur.fetchone():
            flash('Username already taken. Choose another.', 'danger')
            return render_template('register.html')
        cur.execute("SELECT id FROM users WHERE LOWER(email) = %s", (email,))
        if cur.fetchone():
            flash('An account with that email already exists.', 'danger')
            return render_template('register.html')

        pw_hash = generate_password_hash(password)
        cur.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
            (username, email, pw_hash)
        )
        get_db().commit()
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        cur = get_cursor()
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cur.fetchone()

        if not user or not check_password_hash(user['password_hash'], password):
            flash('Invalid username or password.', 'danger')
            return render_template('login.html')

        if user.get('is_blocked'):
            flash('Your account has been blocked by an admin.', 'danger')
            return render_template('login.html')

        # Store user info in session
        session.clear()
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role']     = user['role']

        flash(f"Welcome back, {user['username']}!", 'success')
        return redirect(url_for('dashboard'))

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('home'))


# ─── Password Recovery ────────────────────────────────────────────────────────

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    """Step 1: user submits their email → we generate a token and mail them."""
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        if not email:
            flash('Please enter your email address.', 'danger')
            return render_template('forgot_password.html')

        cur = get_cursor()
        cur.execute("SELECT id, username FROM users WHERE LOWER(email) = %s", (email,))
        user = cur.fetchone()

        # Always show the same message to avoid leaking which emails are registered
        if user:
            token      = secrets.token_urlsafe(32)
            expires_at = datetime.now() + timedelta(hours=1)
            cur.execute(
                "INSERT INTO password_reset_tokens (user_id, token, expires_at) VALUES (%s, %s, %s)",
                (user['id'], token, expires_at)
            )
            get_db().commit()

            reset_url = url_for('reset_password', token=token, _external=True)

            # Try to send email; fall back to flash link if SMTP not configured
            mail_configured = bool(os.getenv('MAIL_USERNAME'))
            if mail_configured:
                try:
                    msg = Message(
                        subject='PetBazaar – Reset Your Password',
                        recipients=[email],
                        html=render_template('email_reset.html',
                                             username=user['username'],
                                             reset_url=reset_url,
                                             expires_minutes=60)
                    )
                    mail.send(msg)
                except Exception:
                    # SMTP failure — show the link in flash so dev can still test
                    flash(f'Email delivery failed. Dev link: {reset_url}', 'warning')
                    return redirect(url_for('login'))
            else:
                # Dev mode: no SMTP configured — surface the link directly
                flash(
                    f'[DEV] No SMTP configured. Reset link (valid 1 h): {reset_url}',
                    'warning'
                )
                return redirect(url_for('login'))

        flash('If that email is registered you will receive a reset link shortly.', 'success')
        return redirect(url_for('login'))

    return render_template('forgot_password.html')


@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Step 2: user clicks the link → enters new password."""
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    cur = get_cursor()
    cur.execute(
        """
        SELECT t.id AS token_id, t.user_id, t.expires_at, t.used, u.username
        FROM   password_reset_tokens t
        JOIN   users u ON u.id = t.user_id
        WHERE  t.token = %s
        """,
        (token,)
    )
    row = cur.fetchone()

    # Validate token
    if not row or row['used'] or row['expires_at'] < datetime.now():
        flash('This password reset link is invalid or has expired.', 'danger')
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        password = request.form.get('password', '').strip()
        confirm  = request.form.get('confirm', '').strip()

        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return render_template('reset_password.html', token=token)
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('reset_password.html', token=token)

        pw_hash = generate_password_hash(password)
        # Update password and mark token as used — both in one commit
        cur.execute("UPDATE users SET password_hash = %s WHERE id = %s",
                    (pw_hash, row['user_id']))
        cur.execute("UPDATE password_reset_tokens SET used = 1 WHERE id = %s",
                    (row['token_id'],))
        get_db().commit()

        flash('Password updated successfully! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('reset_password.html', token=token)


# ─── Dashboard ───────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    cur = get_cursor()
    cur.execute(
        "SELECT COUNT(*) AS cnt FROM pets WHERE user_id = %s",
        (session['user_id'],)
    )
    pet_count = cur.fetchone()['cnt']

    cur.execute(
        "SELECT COUNT(*) AS cnt FROM favorites WHERE user_id = %s",
        (session['user_id'],)
    )
    fav_count = cur.fetchone()['cnt']

    return render_template('dashboard.html',
                           pet_count=pet_count, fav_count=fav_count)


# ─── Upload Pet ──────────────────────────────────────────────────────────────

@app.route('/upload_pet', methods=['GET', 'POST'])
@login_required
def upload_pet():
    if request.method == 'POST':
        # --- collect form values ---
        pet_type    = request.form.get('pet_type', '').strip()
        pet_name    = request.form.get('pet_name', '').strip()
        gender      = request.form.get('gender', '').strip()
        price       = request.form.get('price') or 0
        negotiable  = 1 if request.form.get('negotiable') else 0
        adoption    = request.form.get('adoption_type', '').strip()
        description = request.form.get('description', '').strip()
        contact     = request.form.get('contact_number', '').strip()
        whatsapp    = request.form.get('whatsapp_number', '').strip()
        pincode     = request.form.get('pincode', '').strip()
        address     = request.form.get('address', '').strip()

        # --- parse GPS coordinates (mandatory) ---
        try:
            latitude  = float(request.form.get('latitude', ''))
            longitude = float(request.form.get('longitude', ''))
        except (ValueError, TypeError):
            latitude = longitude = None

        # --- required field check ---
        if not all([pet_type, pet_name, gender, adoption, contact, pincode]):
            flash('Please fill in all required fields.', 'danger')
            return render_template('upload_pet.html')
        if latitude is None or longitude is None:
            flash('GPS location is required. Please click "Get My Location".', 'danger')
            return render_template('upload_pet.html')

        # --- image validation ---
        files = request.files.getlist('images')
        valid_files = [
            f for f in files
            if f and f.filename and allowed_file(f.filename)
        ][:MAX_IMAGES]

        if not valid_files:
            flash('Please upload at least one JPG/PNG image (max 5).', 'danger')
            return render_template('upload_pet.html')

        db  = get_db()
        cur = db.cursor(dictionary=True)

        # --- insert pet record ---
        cur.execute(
            """
            INSERT INTO pets
              (user_id, pet_type, pet_name, gender, price, negotiable,
               adoption_type, description, contact_number, whatsapp_number,
               pincode, latitude, longitude, address)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (session['user_id'], pet_type, pet_name, gender, price,
             negotiable, adoption, description, contact, whatsapp,
             pincode, latitude, longitude, address)
        )
        pet_id = cur.lastrowid

        # --- save images ---
        for f in valid_files:
            unique_name = make_unique_filename(pet_id, f.filename)
            f.save(os.path.join(UPLOAD_FOLDER, unique_name))
            cur.execute(
                "INSERT INTO pet_images (pet_id, image_filename) VALUES (%s, %s)",
                (pet_id, unique_name)
            )

        db.commit()
        flash('Pet listing uploaded successfully!', 'success')
        return redirect(url_for('my_pets'))

    return render_template('upload_pet.html')


# ─── My Pets ─────────────────────────────────────────────────────────────────

@app.route('/my_pets')
@login_required
def my_pets():
    cur = get_cursor()
    cur.execute(
        """
        SELECT p.*,
               (SELECT image_filename
                FROM pet_images
                WHERE pet_id = p.id
                LIMIT 1) AS cover
        FROM pets p
        WHERE p.user_id = %s
        ORDER BY p.created_at DESC
        """,
        (session['user_id'],)
    )
    pets = cur.fetchall()
    return render_template('my_pets.html', pets=pets)


# ─── Edit Pet ────────────────────────────────────────────────────────────────

@app.route('/edit_pet/<int:pet_id>', methods=['GET', 'POST'])
@login_required
def edit_pet(pet_id):
    cur = get_cursor()
    cur.execute("SELECT * FROM pets WHERE id = %s", (pet_id,))
    pet = cur.fetchone()

    if not pet:
        abort(404)
    # Only the owner or an admin can edit
    if pet['user_id'] != session['user_id'] and session.get('role') != 'admin':
        abort(403)

    cur.execute("SELECT * FROM pet_images WHERE pet_id = %s", (pet_id,))
    images = cur.fetchall()

    if request.method == 'POST':
        pet_type    = request.form.get('pet_type', '').strip()
        pet_name    = request.form.get('pet_name', '').strip()
        gender      = request.form.get('gender', '').strip()
        price       = request.form.get('price') or 0
        negotiable  = 1 if request.form.get('negotiable') else 0
        adoption    = request.form.get('adoption_type', '').strip()
        description = request.form.get('description', '').strip()
        contact     = request.form.get('contact_number', '').strip()
        whatsapp    = request.form.get('whatsapp_number', '').strip()
        pincode     = request.form.get('pincode', '').strip()
        address     = request.form.get('address', '').strip()

        try:
            latitude  = float(request.form.get('latitude', ''))
            longitude = float(request.form.get('longitude', ''))
        except (ValueError, TypeError):
            # Keep existing DB coords if form fields are empty
            latitude  = pet.get('latitude')
            longitude = pet.get('longitude')

        db  = get_db()
        db_cur = db.cursor(dictionary=True)

        db_cur.execute(
            """
            UPDATE pets SET
              pet_type=%s, pet_name=%s, gender=%s, price=%s,
              negotiable=%s, adoption_type=%s, description=%s,
              contact_number=%s, whatsapp_number=%s, pincode=%s,
              latitude=%s, longitude=%s, address=%s
            WHERE id=%s
            """,
            (pet_type, pet_name, gender, price, negotiable, adoption,
             description, contact, whatsapp, pincode,
             latitude, longitude, address, pet_id)
        )

        # Handle additional images (up to remaining slots)
        files = request.files.getlist('images')
        valid_files = [
            f for f in files
            if f and f.filename and allowed_file(f.filename)
        ]
        remaining = MAX_IMAGES - len(images)
        for f in valid_files[:remaining]:
            unique_name = make_unique_filename(pet_id, f.filename)
            f.save(os.path.join(UPLOAD_FOLDER, unique_name))
            db_cur.execute(
                "INSERT INTO pet_images (pet_id, image_filename) VALUES (%s, %s)",
                (pet_id, unique_name)
            )

        db.commit()
        flash('Pet listing updated successfully!', 'success')
        return redirect(url_for('edit_pet', pet_id=pet_id))

    return render_template('edit_pet.html', pet=pet, images=images)


@app.route('/delete_image/<int:image_id>', methods=['POST'])
@login_required
def delete_image(image_id):
    """Delete a single image from a pet listing."""
    cur = get_cursor()
    cur.execute(
        """
        SELECT pi.*, p.user_id
        FROM pet_images pi
        JOIN pets p ON p.id = pi.pet_id
        WHERE pi.id = %s
        """,
        (image_id,)
    )
    img = cur.fetchone()
    if not img:
        abort(404)
    if img['user_id'] != session['user_id'] and session.get('role') != 'admin':
        abort(403)

    # Remove file from disk
    path = os.path.join(UPLOAD_FOLDER, img['image_filename'])
    if os.path.exists(path):
        os.remove(path)

    db = get_db()
    db_cur = db.cursor()
    db_cur.execute("DELETE FROM pet_images WHERE id = %s", (image_id,))
    db.commit()

    # AJAX request from fetch() — return JSON
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'ok': True})

    flash('Image removed.', 'info')
    return redirect(url_for('edit_pet', pet_id=img['pet_id']))


@app.route('/delete_pet/<int:pet_id>', methods=['POST'])
@login_required
def delete_pet(pet_id):
    """Delete a pet listing and all its images."""
    cur = get_cursor()
    cur.execute("SELECT * FROM pets WHERE id = %s", (pet_id,))
    pet = cur.fetchone()

    if not pet:
        abort(404)
    if pet['user_id'] != session['user_id'] and session.get('role') != 'admin':
        abort(403)

    # Remove image files from disk
    delete_pet_images_from_disk(pet_id, cur)

    db = get_db()
    db.cursor().execute("DELETE FROM pets WHERE id = %s", (pet_id,))
    db.commit()
    flash('Pet listing deleted.', 'info')
    return redirect(url_for('my_pets'))


# ─── Home / Public Pet List ──────────────────────────────────────────────────

@app.route('/')
def home():
    """
    Public homepage with pet cards and search/filter functionality.
    Supports:
      - exact pincode search
      - nearby search (GPS / Haversine within 50 km)
      - pet type, gender, adoption type filters
      - price range filter
      - sort options
    """
    cur = get_cursor()

    # Collect filter params
    pincode   = request.args.get('pincode', '').strip()
    pet_type  = request.args.get('pet_type', '').strip()
    gender    = request.args.get('gender', '').strip()
    adoption  = request.args.get('adoption_type', '').strip()
    price_min = request.args.get('price_min', '').strip()
    price_max = request.args.get('price_max', '').strip()
    sort      = request.args.get('sort', 'newest')

    # Nearby search params
    try:
        nearby_lat = float(request.args.get('lat', ''))
        nearby_lng = float(request.args.get('lng', ''))
    except (ValueError, TypeError):
        nearby_lat = nearby_lng = None

    query  = """
        SELECT p.*,
               (SELECT image_filename
                FROM pet_images
                WHERE pet_id = p.id
                LIMIT 1) AS cover
        FROM pets p
        WHERE 1=1
    """
    params = []

    # Location filter: nearby (GPS) takes priority over exact pincode
    if nearby_lat is not None and nearby_lng is not None:
        # Haversine formula — filters pets within NEARBY_RADIUS_KM km
        # Safe to embed validated float literals directly into ORDER BY
        haversine = (
            "(6371 * ACOS(LEAST(1.0,"
            " COS(RADIANS(%s)) * COS(RADIANS(p.latitude))"
            " * COS(RADIANS(p.longitude) - RADIANS(%s))"
            " + SIN(RADIANS(%s)) * SIN(RADIANS(p.latitude)))))"
        )
        query  += " AND p.latitude IS NOT NULL AND p.longitude IS NOT NULL"
        query  += f" AND {haversine} <= %s"
        params += [nearby_lat, nearby_lng, nearby_lat, NEARBY_RADIUS_KM]
    elif pincode:
        query += " AND p.pincode = %s"
        params.append(pincode)

    if pet_type:
        query += " AND p.pet_type = %s"
        params.append(pet_type)
    if gender:
        query += " AND p.gender = %s"
        params.append(gender)
    if adoption:
        query += " AND p.adoption_type = %s"
        params.append(adoption)
    if price_min:
        query += " AND p.price >= %s"
        params.append(float(price_min))
    if price_max:
        query += " AND p.price <= %s"
        params.append(float(price_max))

    if nearby_lat is not None and nearby_lng is not None:
        # Sort by distance when in nearby mode
        query += (
            " ORDER BY (6371 * ACOS(LEAST(1.0,"
            f" COS(RADIANS({nearby_lat})) * COS(RADIANS(p.latitude))"
            f" * COS(RADIANS(p.longitude) - RADIANS({nearby_lng}))"
            f" + SIN(RADIANS({nearby_lat})) * SIN(RADIANS(p.latitude)))))"
            " ASC"
        )
    else:
        order_map = {
            'newest':     'p.created_at DESC',
            'oldest':     'p.created_at ASC',
            'price_low':  'p.price ASC',
            'price_high': 'p.price DESC',
        }
        query += f" ORDER BY {order_map.get(sort, 'p.created_at DESC')}"

    cur.execute(query, params)
    pets = cur.fetchall()

    return render_template('home.html', pets=pets,
                           filters=request.args, sort=sort,
                           nearby_active=(nearby_lat is not None))


# ─── Pet Details ─────────────────────────────────────────────────────────────

@app.route('/pet/<int:pet_id>')
def pet_details(pet_id):
    cur = get_cursor()
    cur.execute("SELECT * FROM pets WHERE id = %s", (pet_id,))
    pet = cur.fetchone()
    if not pet:
        abort(404)

    cur.execute("SELECT * FROM pet_images WHERE pet_id = %s", (pet_id,))
    images = cur.fetchall()

    # Check if current user has favorited this pet
    is_favorite = False
    if 'user_id' in session:
        cur.execute(
            "SELECT id FROM favorites WHERE user_id=%s AND pet_id=%s",
            (session['user_id'], pet_id)
        )
        is_favorite = cur.fetchone() is not None

    return render_template('pet_details.html', pet=pet,
                           images=images, is_favorite=is_favorite)


# ─── Favorites ───────────────────────────────────────────────────────────────

@app.route('/favorite/<int:pet_id>', methods=['POST'])
@login_required
def toggle_favorite(pet_id):
    cur = get_cursor()
    cur.execute(
        "SELECT id FROM favorites WHERE user_id=%s AND pet_id=%s",
        (session['user_id'], pet_id)
    )
    existing = cur.fetchone()

    db = get_db()
    if existing:
        db.cursor().execute(
            "DELETE FROM favorites WHERE user_id=%s AND pet_id=%s",
            (session['user_id'], pet_id)
        )
        flash('Removed from favorites.', 'info')
    else:
        db.cursor().execute(
            "INSERT INTO favorites (user_id, pet_id) VALUES (%s, %s)",
            (session['user_id'], pet_id)
        )
        flash('Added to favorites!', 'success')

    db.commit()
    return redirect(url_for('pet_details', pet_id=pet_id))


@app.route('/favorites')
@login_required
def favorites():
    cur = get_cursor()
    cur.execute(
        """
        SELECT p.*,
               (SELECT image_filename
                FROM pet_images
                WHERE pet_id = p.id
                LIMIT 1) AS cover,
               f.id AS fav_id
        FROM favorites f
        JOIN pets p ON p.id = f.pet_id
        WHERE f.user_id = %s
        ORDER BY f.created_at DESC
        """,
        (session['user_id'],)
    )
    pets = cur.fetchall()
    return render_template('favorites.html', pets=pets)


# ─── Report Pet ──────────────────────────────────────────────────────────────

@app.route('/report/<int:pet_id>', methods=['GET', 'POST'])
def report_pet(pet_id):
    cur = get_cursor()
    cur.execute("SELECT id, pet_name FROM pets WHERE id = %s", (pet_id,))
    pet = cur.fetchone()
    if not pet:
        abort(404)

    if request.method == 'POST':
        reason        = request.form.get('reason', '').strip()
        reporter_name = request.form.get('reporter_name', '').strip()

        if not reason:
            flash('Please provide a reason for the report.', 'danger')
            return render_template('reports.html', pet=pet)

        db = get_db()
        db.cursor().execute(
            "INSERT INTO reports (pet_id, reporter_name, reason) VALUES (%s,%s,%s)",
            (pet_id, reporter_name or None, reason)
        )
        db.commit()
        flash('Your report has been submitted. Thank you!', 'success')
        return redirect(url_for('pet_details', pet_id=pet_id))

    return render_template('reports.html', pet=pet)


# ─── Admin Panel ─────────────────────────────────────────────────────────────

@app.route('/admin')
@admin_required
def admin_panel():
    cur = get_cursor()

    # Summary stats
    cur.execute("SELECT COUNT(*) AS cnt FROM pets")
    pet_count = cur.fetchone()['cnt']
    cur.execute("SELECT COUNT(*) AS cnt FROM users")
    user_count = cur.fetchone()['cnt']
    cur.execute("SELECT COUNT(*) AS cnt FROM reports")
    report_count = cur.fetchone()['cnt']

    # All pets with owner username
    cur.execute(
        """
        SELECT p.*,
               u.username,
               (SELECT image_filename
                FROM pet_images
                WHERE pet_id = p.id
                LIMIT 1) AS cover
        FROM pets p
        JOIN users u ON u.id = p.user_id
        ORDER BY p.created_at DESC
        """
    )
    pets = cur.fetchall()

    # All users
    cur.execute("SELECT id, username, role, is_blocked, created_at FROM users ORDER BY created_at DESC")
    users = cur.fetchall()

    return render_template(
        'admin.html',
        pets=pets, users=users,
        pet_count=pet_count,
        user_count=user_count,
        report_count=report_count,
    )


@app.route('/admin/delete_pet/<int:pet_id>', methods=['POST'])
@admin_required
def admin_delete_pet(pet_id):
    cur = get_cursor()
    delete_pet_images_from_disk(pet_id, cur)
    db = get_db()
    db.cursor().execute("DELETE FROM pets WHERE id = %s", (pet_id,))
    db.commit()
    flash('Pet listing removed by admin.', 'info')
    return redirect(url_for('admin_panel'))


@app.route('/admin/block_user/<int:user_id>', methods=['POST'])
@admin_required
def admin_block_user(user_id):
    if user_id == session['user_id']:
        flash("You cannot block your own account.", 'danger')
        return redirect(url_for('admin_panel'))

    db = get_db()
    db.cursor().execute(
        "UPDATE users SET is_blocked = NOT is_blocked WHERE id = %s",
        (user_id,)
    )
    db.commit()
    flash('User block status toggled.', 'info')
    return redirect(url_for('admin_panel'))


@app.route('/admin/reports')
@admin_required
def admin_reports():
    cur = get_cursor()
    cur.execute(
        """
        SELECT r.*, p.pet_name, p.id AS pid
        FROM reports r
        JOIN pets p ON p.id = r.pet_id
        ORDER BY r.created_at DESC
        """
    )
    reports = cur.fetchall()
    return render_template('admin_reports.html', reports=reports)


@app.route('/admin/delete_report/<int:report_id>', methods=['POST'])
@admin_required
def admin_delete_report(report_id):
    db = get_db()
    db.cursor().execute("DELETE FROM reports WHERE id = %s", (report_id,))
    db.commit()
    flash('Report dismissed.', 'info')
    return redirect(url_for('admin_reports'))


# ─── Chat / Messaging ────────────────────────────────────────────────────────

@app.route('/api/messages/<int:pet_id>', methods=['GET'])
@login_required
def get_messages(pet_id):
    """Return JSON message thread between current user and the pet owner."""
    cur = get_cursor()
    cur.execute("SELECT user_id FROM pets WHERE id = %s", (pet_id,))
    pet = cur.fetchone()
    if not pet:
        return jsonify([])

    seller_id = pet['user_id']
    me        = session['user_id']
    other_id  = request.args.get('buyer_id', type=int, default=None)

    # If seller is viewing, they must pass ?buyer_id=X
    if me == seller_id:
        if not other_id:
            return jsonify([])
        a, b = other_id, seller_id
    else:
        a, b = me, seller_id

    cur.execute(
        """
        SELECT m.*, u.username AS sender_name
        FROM messages m
        JOIN users u ON u.id = m.sender_id
        WHERE m.pet_id = %s
          AND ((m.sender_id = %s AND m.receiver_id = %s)
               OR (m.sender_id = %s AND m.receiver_id = %s))
        ORDER BY m.created_at ASC
        """,
        (pet_id, a, b, b, a)
    )
    rows = cur.fetchall()

    # Mark incoming messages as read
    cur.execute(
        "UPDATE messages SET is_read=1 WHERE pet_id=%s AND receiver_id=%s AND is_read=0",
        (pet_id, me)
    )
    get_db().commit()

    return jsonify([
        {
            'sender_name': r['sender_name'],
            'message':     r['message'],
            'time':        r['created_at'].strftime('%d %b %H:%M'),
            'is_mine':     r['sender_id'] == me,
        }
        for r in rows
    ])


@app.route('/api/messages/<int:pet_id>', methods=['POST'])
@login_required
def send_message(pet_id):
    """Send a message about a pet (buyer→seller or seller→buyer)."""
    cur = get_cursor()
    cur.execute("SELECT user_id FROM pets WHERE id = %s", (pet_id,))
    pet = cur.fetchone()
    if not pet:
        return jsonify({'error': 'Pet not found'}), 404

    seller_id = pet['user_id']
    sender_id = session['user_id']
    data      = request.get_json(force=True)
    message   = (data.get('message') or '').strip()

    if not message:
        return jsonify({'error': 'Empty message'}), 400

    # Seller replies to a specific buyer passed as receiver_id
    if sender_id == seller_id:
        receiver_id = data.get('receiver_id')
        if not receiver_id:
            return jsonify({'error': 'No receiver'}), 400
    else:
        receiver_id = seller_id

    cur.execute(
        "INSERT INTO messages (pet_id, sender_id, receiver_id, message) VALUES (%s,%s,%s,%s)",
        (pet_id, sender_id, receiver_id, message)
    )
    get_db().commit()
    return jsonify({'status': 'ok'})


@app.route('/conversations')
@login_required
def conversations():
    """List all chat conversations for the logged-in user."""
    cur = get_cursor()
    me = session['user_id']

    # Step 1: get latest message id per (pet, other_user) pair — only grouped cols
    cur.execute(
        """
        SELECT
            pet_id,
            IF(sender_id=%s, receiver_id, sender_id) AS other_id,
            MAX(id)         AS last_msg_id,
            MAX(created_at) AS last_time
        FROM messages
        WHERE sender_id=%s OR receiver_id=%s
        GROUP BY pet_id, IF(sender_id=%s, receiver_id, sender_id)
        ORDER BY last_time DESC
        """,
        (me, me, me, me)
    )
    threads = cur.fetchall()

    convos = []
    for t in threads:
        # Step 2: fetch pet info, other user name, last message text, unread count
        cur.execute(
            """
            SELECT
                p.pet_name,
                p.pet_type,
                (SELECT image_filename FROM pet_images WHERE pet_id=p.id LIMIT 1) AS cover,
                u.username  AS other_name,
                ml.message  AS last_msg,
                (SELECT COUNT(*) FROM messages
                 WHERE pet_id=%s AND sender_id=%s AND receiver_id=%s AND is_read=0
                ) AS unread
            FROM pets  p
            JOIN users u  ON u.id  = %s
            JOIN messages ml ON ml.id = %s
            WHERE p.id = %s
            """,
            (t['pet_id'], t['other_id'], me,
             t['other_id'], t['last_msg_id'], t['pet_id'])
        )
        row = cur.fetchone()
        if row:
            row['pet_id']   = t['pet_id']
            row['other_id'] = t['other_id']
            row['last_time'] = t['last_time']
            convos.append(row)

    return render_template('conversations.html', convos=convos)


@app.route('/unread_count')
@login_required
def unread_count():
    """Return JSON unread message count for navbar badge."""
    cur = get_cursor()
    cur.execute(
        "SELECT COUNT(*) AS cnt FROM messages WHERE receiver_id=%s AND is_read=0",
        (session['user_id'],)
    )
    return jsonify({'count': cur.fetchone()['cnt']})


# ─── Error Handlers ──────────────────────────────────────────────────────────

@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', code=403,
                           message='You are not authorised to do that.'), 403


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404,
                           message='Page not found.'), 404


@app.errorhandler(413)
def too_large(e):
    flash('Upload too large. Maximum is 16 MB total.', 'danger')
    return redirect(request.referrer or url_for('home'))


# ─── Entry Point ─────────────────────────────────────────────────────────────

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0')
