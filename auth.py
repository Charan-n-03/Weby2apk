"""
Authentication blueprint — Google OAuth via Authlib.
Handles login, logout, callback, and user creation.
"""
from flask import Blueprint, render_template, redirect, url_for, session, flash, current_app, request
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
import bcrypt
from models import db, User
from datetime import datetime, timezone
from functools import wraps
import logging

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__)

# ── Flask-Login setup ────────────────────────────────────────────
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please sign in to continue.'
login_manager.login_message_category = 'info'

# ── Authlib OAuth setup ─────────────────────────────────────────
def init_auth(app):
    """Initialize auth extensions with the Flask app."""
    login_manager.init_app(app)


@login_manager.user_loader
def load_user(user_id):
    """Load user by ID for Flask-Login session management."""
    return db.session.get(User, int(user_id))


@login_manager.unauthorized_handler
def unauthorized():
    """Handle unauthorized access — redirect to login."""
    flash('Please sign in to access this page.', 'warning')
    return redirect(url_for('auth.login', next=request.url))


# ── Admin decorator ─────────────────────────────────────────────
def admin_required(f):
    """Decorator: requires user to be authenticated AND admin."""
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_admin:
            flash('Admin access required.', 'danger')
            return redirect(url_for('main.index'))
        return f(*args, **kwargs)
    return decorated_function


# ── Routes ───────────────────────────────────────────────────────

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Render login page or handle local login."""
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        identifier = request.form.get('identifier', '').strip()
        password = request.form.get('password', '')
        
        user = User.query.filter((User.email == identifier) | (User.phone == identifier)).first()
        if user and user.password_hash:
            if bcrypt.checkpw(password.encode('utf-8'), user.password_hash.encode('utf-8')):
                if not user.is_active:
                    flash('Account is deactivated.', 'danger')
                    return redirect(url_for('auth.login'))
                
                user.last_login = datetime.now(timezone.utc)
                db.session.commit()
                login_user(user)
                next_url = session.pop('next_url', None)
                flash(f'Welcome back, {user.name or "friend"}!', 'success')
                return redirect(next_url or url_for('main.index'))
                
        flash('Invalid credentials. Try again or login with Google.', 'danger')

    next_url = request.args.get('next')
    if next_url:
        session['next_url'] = next_url
    return render_template('login.html')

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """Register a new user using email or phone."""
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
        
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip() or None
        phone = request.form.get('phone', '').strip() or None
        password = request.form.get('password', '')
        
        if not (email or phone) or not password:
            flash('Please provide an email or phone number, and a password.', 'danger')
            return redirect(url_for('auth.register'))
            
        if email and User.query.filter_by(email=email).first():
            flash('Email is already registered.', 'danger')
            return redirect(url_for('auth.register'))
            
        if phone and User.query.filter_by(phone=phone).first():
            flash('Phone number is already registered.', 'danger')
            return redirect(url_for('auth.register'))
            
        hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        user = User(
            name=name,
            email=email,
            phone=phone,
            password_hash=hashed,
            is_admin=False
        )
        db.session.add(user)
        db.session.commit()
        
        login_user(user)
        flash('Registration successful! Welcome!', 'success')
        return redirect(url_for('main.index'))
        
    return render_template('register.html')




@auth_bp.route('/logout')
@login_required
def logout():
    """Log the user out."""
    logout_user()
    session.clear()
    flash('You have been signed out.', 'info')
    
    # Force deletion of any persistent flask-login remember cookies
    response = current_app.make_response(redirect(url_for('main.index')))
    response.delete_cookie('remember_token')
    return response
