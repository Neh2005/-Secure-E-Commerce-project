# create_db_debug.py
# Utility script to initialize and create all database tables using SQLAlchemy metadata.
import traceback, os
from config import Config
from sqlalchemy import create_engine, text
from models import db  

print("CWD:", os.getcwd())
uri = Config.SQLALCHEMY_DATABASE_URI
print("Using URI:", uri)

try:
    engine = create_engine(uri)
    print("Engine created. Attempting connect() ...")
    with engine.connect() as conn:
        r = conn.execute(text("SELECT 1"))
        print("Engine simple query OK:", list(r))
    print("Now trying db.metadata.create_all(bind=engine) ...")
    db.metadata.create_all(bind=engine)
    print("db.metadata.create_all() finished OK")
except Exception:
    print("FAILED during engine/connect/create_all. Full traceback below:")
    traceback.print_exc()
