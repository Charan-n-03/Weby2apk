"""
Web → APK Converter — Main Flask Application

Routes:
  /                     Home page (URL input form)
  /convert              POST - start conversion
  /status/<id>          Check build status (JSON for AJAX polling)
  /result/<id>          View conversion result
  /download/<id>        Download built APK
  /history              User's conversion history
  /admin                Admin dashboard
  /api/convert          JSON API endpoint
  /api/status/<id>      JSON API status check

Auth (via auth.py):
  /login                Google OAuth redirect
  /login/callback       OAuth callback
  /logout               Sign out
"""
import os
import json
import threading
import logging
from pathlib import Path
from datetime import datetime, timezone

from flask import (
    Flask, Blueprint, render_template, request, redirect,
    url_for, jsonify, send_file, flash, abort,
)
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import login_required, current_user

from config import config_by_name
from models import db, User, Conversion
from converter import fetch_and_transform, validate_url
from apk_builder import build_apk, APKBuildError, sanitize_package_name
from auth import auth_bp, init_auth, admin_required

# ── Logging ──────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
)
logger = logging.getLogger(__name__)

# ── App factory ──────────────────────────────────────────────────


def create_app(config_name=None):
    """Application factory — creates and configures the Flask app."""
    if config_name is None:
        config_name = os.getenv('FLASK_ENV', 'development')

    app = Flask(__name__)
    app.config.from_object(config_by_name.get(config_name, config_by_name['default']))

    # Initialize extensions
    db.init_app(app)
    Migrate(app, db)
    CSRFProtect(app)

    # Rate limiter
    limiter = Limiter(
        key_func=get_remote_address,
        app=app,
        default_limits=["200 per hour"],
        storage_uri="memory://",
    )

    # Auth
    init_auth(app)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)

    # Create APK output directory
    apk_dir = Path(app.config.get('APK_OUTPUT_DIR', './apk_output'))
    apk_dir.mkdir(parents=True, exist_ok=True)

    # CLI commands
    @app.cli.command('init-db')
    def init_db():
        """Create all database tables."""
        db.create_all()
        print('Database tables created.')

    @app.cli.command('create-admin')
    def create_admin():
        """Promote a user to admin by email."""
        import sys
        email = input("Enter user email to promote: ").strip()
        user = User.query.filter_by(email=email).first()
        if not user:
            print(f"User with email '{email}' not found.")
            sys.exit(1)
        user.is_admin = True
        db.session.commit()
        print(f"User '{email}' is now an admin.")

    # Error handlers
    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Not found'}), 404
        return render_template('errors/404.html'), 404

    @app.errorhandler(429)
    def rate_limited(e):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Rate limit exceeded. Try again later.'}), 429
        flash('Too many requests. Please slow down.', 'warning')
        return redirect(url_for('main.index'))

    @app.errorhandler(500)
    def server_error(e):
        logger.error(f"Server error: {e}", exc_info=True)
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Internal server error'}), 500
        return render_template('errors/500.html'), 500

    # Apply rate limits
    limiter.limit("10 per hour")(convert_view)
    limiter.limit("10 per hour")(api_convert_view)

    return app


# ══════════════════════════════════════════════════════════════════
# MAIN BLUEPRINT — Web routes
# ══════════════════════════════════════════════════════════════════

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    """Landing page — URL input form."""
    recent = []
    if current_user.is_authenticated:
        recent = (
            Conversion.query
            .filter_by(user_id=current_user.id)
            .order_by(Conversion.created_at.desc())
            .limit(5)
            .all()
        )
    return render_template('index.html', recent=recent)


@main_bp.route('/convert', methods=['POST'])
@login_required
def convert():
    """Start a website-to-APK conversion."""
    return convert_view()


def convert_view():
    """Actual conversion logic (separated for rate limiter access)."""
    url = request.form.get('url', '').strip()
    app_name = request.form.get('app_name', '').strip()
    package_suffix = request.form.get('package_name', '').strip()

    # Validate URL
    try:
        url = validate_url(url)
    except ValueError as e:
        flash(str(e), 'danger')
        return redirect(url_for('main.index'))

    # Sanitize app name
    if not app_name:
        app_name = url.split('//')[1].split('/')[0]  # Use domain as fallback

    # Build package name
    pkg_suffix = sanitize_package_name(package_suffix or app_name)
    package_name = f'com.web2apk.{pkg_suffix}'

    # Handle custom icon upload
    custom_icon = request.files.get('custom_icon')
    custom_icon_url = ''
    if custom_icon and custom_icon.filename:
        from werkzeug.utils import secure_filename
        import time
        import os
        filename = secure_filename(f"{current_user.id}_{int(time.time())}_{custom_icon.filename}")
        upload_dir = os.path.join(current_app.root_path, 'static', 'uploads')
        os.makedirs(upload_dir, exist_ok=True)
        custom_icon.save(os.path.join(upload_dir, filename))
        custom_icon_url = f"/static/uploads/{filename}"

    # Create conversion record
    conversion = Conversion(
        user_id=current_user.id,
        url=url,
        app_name=app_name,
        package_name=package_name,
        status='pending',
        favicon=custom_icon_url or None
    )
    db.session.add(conversion)
    db.session.commit()

    # Start build in background thread
    app = current_app._get_current_object()
    thread = threading.Thread(
        target=_run_conversion,
        args=(app, conversion.id),
        daemon=True,
    )
    thread.start()

    return redirect(url_for('main.result', id=conversion.id))


def _run_conversion(app, conversion_id):
    """Background task: scrape website and build APK."""
    with app.app_context():
        conversion = db.session.get(Conversion, conversion_id)
        if not conversion:
            return

        try:
            # Phase 1: Scrape
            conversion.status = 'scraping'
            db.session.commit()

            data = fetch_and_transform(conversion.url)
            if data.get('error'):
                conversion.status = 'error'
                conversion.error_message = data['error']
                db.session.commit()
                return

            conversion.title = data['title']
            if not conversion.favicon:  # Respect custom icon upload
                conversion.favicon = data['favicon']
            conversion.theme_color = data.get('theme_color', '#1D9E75')
            conversion.nav_json = data['links']
            db.session.commit()

            # Refresh conversion to catch cancellations from UI
            db.session.refresh(conversion)
            if conversion.status in ['cancelled', 'error']:
                logger.info(f"Conversion {conversion_id} aborted by user.")
                return

            # Phase 2: Build APK
            conversion.status = 'building'
            db.session.commit()

            apk_path = build_apk(
                target_url=conversion.url,
                app_name=conversion.app_name or data['title'],
                package_name=conversion.package_name,
                icon_url=conversion.favicon,
                theme_color=data.get('theme_color', '#1D9E75'),
                android_sdk_path=app.config.get('ANDROID_SDK_PATH', ''),
                output_dir=app.config.get('APK_OUTPUT_DIR', './apk_output'),
            )

            conversion.apk_filename = os.path.basename(apk_path)
            conversion.status = 'done'
            conversion.completed_at = datetime.now(timezone.utc)
            db.session.commit()

            logger.info(f"Conversion {conversion_id} completed: {apk_path}")

        except APKBuildError as e:
            conversion.status = 'error'
            conversion.error_message = str(e)
            db.session.commit()
            logger.error(f"Conversion {conversion_id} build failed: {e}")

        except Exception as e:
            conversion.status = 'error'
            conversion.error_message = f'Unexpected error: {str(e)}'
            db.session.commit()
            logger.error(f"Conversion {conversion_id} failed: {e}", exc_info=True)


from flask import current_app


@main_bp.route('/result/<int:id>')
@login_required
def result(id):
    """View conversion result page."""
    conversion = Conversion.query.get_or_404(id)
    if conversion.user_id != current_user.id and not current_user.is_admin:
        abort(403)
    return render_template('result.html', conversion=conversion)


@main_bp.route('/status/<int:id>')
@login_required
def status(id):
    """Return conversion status as JSON (for AJAX polling)."""
    conversion = Conversion.query.get_or_404(id)
    if conversion.user_id != current_user.id and not current_user.is_admin:
        return jsonify({'error': 'Forbidden'}), 403
    return jsonify(conversion.to_dict())


@main_bp.route('/download/<int:id>')
@login_required
def download(id):
    """Download the built APK file."""
    conversion = Conversion.query.get_or_404(id)

    # Ownership check
    if conversion.user_id != current_user.id and not current_user.is_admin:
        abort(403)

    if conversion.status != 'done' or not conversion.apk_filename:
        flash('APK is not ready yet.', 'warning')
        return redirect(url_for('main.result', id=id))

    apk_dir = current_app.config.get('APK_OUTPUT_DIR', './apk_output')
    apk_path = Path(apk_dir) / conversion.apk_filename

    if not apk_path.exists():
        flash('APK file not found. It may have been cleaned up.', 'danger')
        return redirect(url_for('main.result', id=id))

    return send_file(
        str(apk_path.resolve()),
        mimetype='application/vnd.android.package-archive',
        download_name=f'{conversion.app_name or "app"}.apk',
        as_attachment=True,
    )


@main_bp.route('/cancel/<int:id>', methods=['POST'])
@login_required
def cancel(id):
    """Cancel an ongoing conversion."""
    conversion = Conversion.query.get_or_404(id)
    if conversion.user_id != current_user.id and not current_user.is_admin:
        abort(403)
        
    if conversion.status in ['pending', 'scraping', 'building']:
        conversion.status = 'error'
        conversion.error_message = 'Cancelled by user.'
        db.session.commit()
        flash('Build cancelled.', 'info')
        
    return redirect(url_for('main.result', id=id))


@main_bp.route('/clear-history', methods=['POST'])
@login_required
def clear_history():
    """Clear all conversion history for the current user."""
    conversions = Conversion.query.filter_by(user_id=current_user.id).all()
    apk_dir = current_app.config.get('APK_OUTPUT_DIR', './apk_output')
    
    for c in conversions:
        if c.apk_filename:
            apk_path = Path(apk_dir) / c.apk_filename
            if apk_path.exists():
                try:
                    apk_path.unlink()
                except OSError:
                    pass
        db.session.delete(c)
        
    db.session.commit()
    flash('Your conversion history has been cleared.', 'success')
    return redirect(url_for('main.history'))


@main_bp.route('/history')
@login_required
def history():
    """Show user's conversion history."""
    page = request.args.get('page', 1, type=int)
    conversions = (
        Conversion.query
        .filter_by(user_id=current_user.id)
        .order_by(Conversion.created_at.desc())
        .paginate(page=page, per_page=20, error_out=False)
    )
    return render_template('history.html', conversions=conversions)


@main_bp.route('/admin')
@admin_required
def admin_dashboard():
    """Admin dashboard — view all users and conversions."""
    users = User.query.order_by(User.created_at.desc()).all()
    recent_conversions = (
        Conversion.query
        .order_by(Conversion.created_at.desc())
        .limit(50)
        .all()
    )
    stats = {
        'total_users': User.query.count(),
        'total_conversions': Conversion.query.count(),
        'successful_builds': Conversion.query.filter_by(status='done').count(),
        'failed_builds': Conversion.query.filter_by(status='error').count(),
    }
    return render_template('admin.html',
                           users=users,
                           conversions=recent_conversions,
                           stats=stats)


@main_bp.route('/admin/toggle-user/<int:user_id>', methods=['POST'])
@admin_required
def toggle_user(user_id):
    """Admin: activate/deactivate a user."""
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot deactivate yourself.", 'warning')
        return redirect(url_for('main.admin_dashboard'))
    user.is_active = not user.is_active
    db.session.commit()
    status_text = 'activated' if user.is_active else 'deactivated'
    flash(f"User {user.email} has been {status_text}.", 'success')
    return redirect(url_for('main.admin_dashboard'))


@main_bp.route('/admin/delete-conversion/<int:id>', methods=['POST'])
@admin_required
def admin_delete_conversion(id):
    """Admin: delete a conversion record."""
    conversion = Conversion.query.get_or_404(id)
    # Also delete APK file if exists
    if conversion.apk_filename:
        apk_dir = current_app.config.get('APK_OUTPUT_DIR', './apk_output')
        apk_path = Path(apk_dir) / conversion.apk_filename
        if apk_path.exists():
            apk_path.unlink()
    db.session.delete(conversion)
    db.session.commit()
    flash(f"Conversion {id} deleted.", 'success')
    return redirect(url_for('main.admin_dashboard'))


# ══════════════════════════════════════════════════════════════════
# API BLUEPRINT — JSON endpoints
# ══════════════════════════════════════════════════════════════════

api_bp = Blueprint('api', __name__, url_prefix='/api')


@api_bp.route('/convert', methods=['POST'])
@login_required
def api_convert():
    """JSON API: start a conversion."""
    return api_convert_view()


def api_convert_view():
    """Actual API conversion logic (separated for rate limiter)."""
    data = request.get_json(force=True, silent=True) or {}
    url = data.get('url', '').strip()

    try:
        url = validate_url(url)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    app_name = data.get('app_name', url.split('//')[1].split('/')[0])
    pkg_suffix = sanitize_package_name(data.get('package_name', '') or app_name)

    conversion = Conversion(
        user_id=current_user.id,
        url=url,
        app_name=app_name,
        package_name=f'com.web2apk.{pkg_suffix}',
        status='pending',
    )
    db.session.add(conversion)
    db.session.commit()

    app = current_app._get_current_object()
    thread = threading.Thread(
        target=_run_conversion,
        args=(app, conversion.id),
        daemon=True,
    )
    thread.start()

    return jsonify({
        'id': conversion.id,
        'status': 'pending',
        'status_url': url_for('api.api_status', id=conversion.id, _external=True),
    }), 202


@api_bp.route('/status/<int:id>')
@login_required
def api_status(id):
    """JSON API: check conversion status."""
    conversion = Conversion.query.get_or_404(id)
    if conversion.user_id != current_user.id and not current_user.is_admin:
        return jsonify({'error': 'Forbidden'}), 403
    result = conversion.to_dict()
    if conversion.status == 'done':
        result['download_url'] = url_for('main.download', id=id, _external=True)
    return jsonify(result)


@api_bp.route('/history')
@login_required
def api_history():
    """JSON API: get user's conversion history."""
    conversions = (
        Conversion.query
        .filter_by(user_id=current_user.id)
        .order_by(Conversion.created_at.desc())
        .limit(20)
        .all()
    )
    return jsonify([c.to_dict() for c in conversions])


# ══════════════════════════════════════════════════════════════════
# Entry point
# ══════════════════════════════════════════════════════════════════

app = create_app()

if __name__ == '__main__':
    app.run(debug=True, port=5000)
