# models.py
# This module defines the database schema for the application using SQLAlchemy ORM.
#Each class represents a table, and each attribute maps to a column. SQLAlchemy
#provides object-relational mapping so Python objects can be stored and retrieved
#from the relational database safely without writing raw SQL.


from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from utils.names import display_name_from_email
from sqlalchemy.dialects.sqlite import JSON
db = SQLAlchemy()
import re
import os
from cryptography.fernet import Fernet


#  Setup encryption for MFA recovery codes
key = os.getenv("DB_ENCRYPTION_KEY")
fernet = Fernet(key.encode()) if key else None


def _display_name_from_email(email: str) -> str:
    local = (email or "").split("@", 1)[0]
    local = local.split("+", 1)[0]
    local = re.sub(r"[._\-]+", " ", local)
    local = re.sub(r"\s+", " ", local).strip()
    return local.title() or "User"


# To store user information
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='buyer', nullable=False)  # user/seller/admin
    is_active = db.Column(db.Boolean, default=True)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)
    @property
    def display_name(self) -> str:
        # if you add a real name later, prefer it:
        real = getattr(self, "name", None)
        return real or display_name_from_email(self.email)
    #  MFA 
    mfa_enabled = db.Column(db.Boolean, default=False, nullable=False)
    _mfa_secret = db.Column("mfa_secret", db.LargeBinary, nullable=True)
    # 10 recovery codes, comma-separated
    _mfa_recovery_codes = db.Column("mfa_recovery_codes", db.LargeBinary, nullable=True)

    @property
    def mfa_secret(self):
        if self._mfa_secret and fernet:
            return fernet.decrypt(self._mfa_secret).decode()
        return None

    @mfa_secret.setter
    def mfa_secret(self, value):
        if value and fernet:
            self._mfa_secret = fernet.encrypt(value.encode())
        else:
            self._mfa_secret = None

    @property
    def mfa_recovery_codes(self):
        if self._mfa_recovery_codes and fernet:
            return fernet.decrypt(self._mfa_recovery_codes).decode()
        return None

    @mfa_recovery_codes.setter
    def mfa_recovery_codes(self, value):
        if value and fernet:
            self._mfa_recovery_codes = fernet.encrypt(value.encode())
        else:
            self._mfa_recovery_codes = None


# To record all the activity 
class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    action = db.Column(db.String(64), nullable=False)
    target_type = db.Column(db.String(64), nullable=True)
    target_id = db.Column(db.Integer, nullable=True)
    ip = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


# Categories store products and digital products store file path for secure download.
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    slug = db.Column(db.String(100), unique=True, nullable=False)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    is_digital = db.Column(db.Boolean, default=False)
    file_path = db.Column(db.String(255))
    image = db.Column(db.String(255))
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    date_added = db.Column(db.DateTime, default=datetime.utcnow)


# To record orders
class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    price = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='paid')  # paid, ready_for_pickup, completed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    receipt_token = db.Column(db.String(512))

#To record transactions
class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)  # who paid
    amount = db.Column(db.Float, nullable=False)
    kind = db.Column(db.String(50), nullable=False)  # 'purchase','seller_upgrade','refund'
    reference = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# To store reviews provided by the buyers
class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(255)) 
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'))
    date_posted = db.Column(db.DateTime, default=datetime.utcnow)


# To record one-time, time-limited token for secure digital product downloads
class DownloadToken(db.Model):
    token = db.Column(db.String(128), primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)


#To store items in the users' cart. Relationship fields allow SQLAlchemy
#to automatically join User and Product objects.
class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    user = db.relationship("User", backref=db.backref("cart_items", lazy="dynamic"))
    product = db.relationship("Product", backref="cart_items")


# AnalyticsEvent keeps a record of each page visit or action users take, 
# so the system can analyze traffic patterns, detect suspicious behavior, or improve the user experience.
class AnalyticsEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=True, index=True)
    kind = db.Column(db.String(64), nullable=False)            
    path = db.Column(db.String(512))
    method = db.Column(db.String(10))
    referrer = db.Column(db.String(512))
    user_agent = db.Column(db.String(512))
    ip = db.Column(db.String(64))
    extra_json = db.Column(db.Text)                             
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)


# to keep track of general security events (System logbook)
# It helps with debugging, auditing, or understanding how the application behaves.
class EventLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, index=True, nullable=True)
    event = db.Column(db.String(64), nullable=False)  
    item_id = db.Column(db.Integer, nullable=True)    
    meta = db.Column(JSON, nullable=True)             
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
