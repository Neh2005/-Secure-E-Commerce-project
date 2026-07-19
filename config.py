# config.py
import os
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')

class Config:
    # Secrets & DB
    SECRET_KEY = os.getenv('SECRET_KEY') or os.urandom(32)
    SQLALCHEMY_DATABASE_URI = os.getenv(
        'DATABASE_URL',
        f"sqlite:///{(BASE_DIR / 'instance' / 'app.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    

    # Uploads
    UPLOAD_FOLDER = os.getenv('UPLOAD_FOLDER', str(BASE_DIR / 'static' / 'uploads'))
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB

    # App settings
    SELLER_UPGRADE_FEE = float(os.getenv('SELLER_UPGRADE_FEE', 10.0))
    DEBUG = True
    ENV = "development"
    # CSRF
    WTF_CSRF_TIME_LIMIT = None

    #  Security hardening switches 
    # Leave in-memory limiter 
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")

    # MFA
    MFA_REQUIRED_FOR_ADMINS = True
    MFA_REMEMBER_DEVICE_DAYS = int(os.getenv("MFA_REMEMBER_DEVICE_DAYS", 30))

    # Host/HTTPS 
    FORCE_HTTPS = os.getenv("FORCE_HTTPS", "0") == "1"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_SECURE = os.getenv("REMEMBER_COOKIE_SECURE", "0") == "1"
    
    # Logging
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
