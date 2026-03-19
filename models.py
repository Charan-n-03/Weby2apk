from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timezone

db = SQLAlchemy()


class User(UserMixin, db.Model):
    """User model — stores Google OAuth profile info."""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    google_id = db.Column(db.String(255), unique=True, nullable=True, index=True)
    email = db.Column(db.String(255), unique=True, nullable=True, index=True)
    phone = db.Column(db.String(50), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=True)
    name = db.Column(db.String(255), nullable=True)
    avatar_url = db.Column(db.String(2048), nullable=True)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    last_login = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    conversions = db.relationship('Conversion', backref='user', lazy='dynamic',
                                  cascade='all, delete-orphan')

    def __repr__(self):
        return f'<User {self.email}>'

    def to_dict(self):
        return {
            'id': self.id,
            'email': self.email,
            'name': self.name,
            'avatar_url': self.avatar_url,
            'is_admin': self.is_admin,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'conversion_count': self.conversions.count(),
        }


class Conversion(db.Model):
    """Tracks each website-to-APK conversion."""
    __tablename__ = 'conversions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'),
                        nullable=False, index=True)
    url = db.Column(db.String(2048), nullable=False)
    app_name = db.Column(db.String(255), nullable=True)
    package_name = db.Column(db.String(255), nullable=True)
    title = db.Column(db.String(512), nullable=True)
    favicon = db.Column(db.String(2048), nullable=True)
    theme_color = db.Column(db.String(7), default='#1D9E75')
    nav_json = db.Column(db.JSON, nullable=True)
    status = db.Column(
        db.Enum('pending', 'scraping', 'building', 'done', 'error',
                name='conversion_status'),
        default='pending',
        nullable=False,
        index=True,
    )
    error_message = db.Column(db.Text, nullable=True)
    apk_filename = db.Column(db.String(512), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = db.Column(db.DateTime, nullable=True)

    def __repr__(self):
        return f'<Conversion {self.id} [{self.status}] {self.url}>'

    def to_dict(self):
        return {
            'id': self.id,
            'url': self.url,
            'app_name': self.app_name,
            'package_name': self.package_name,
            'title': self.title,
            'favicon': self.favicon,
            'theme_color': self.theme_color,
            'status': self.status,
            'error_message': self.error_message,
            'apk_filename': self.apk_filename,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
        }

    @property
    def is_complete(self):
        return self.status == 'done'

    @property
    def is_failed(self):
        return self.status == 'error'

    @property
    def is_in_progress(self):
        return self.status in ('pending', 'scraping', 'building')
