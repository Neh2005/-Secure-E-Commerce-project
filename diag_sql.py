# diag_sqlalchemy.py
#debug script to perform a simple manual diagnostic test to verify that SQLAlchemy 
# can successfully connect to the application's database.
from sqlalchemy import create_engine, text
from config import Config
import traceback

uri = Config.SQLALCHEMY_DATABASE_URI
print("Using URI:", uri)
try:
    engine = create_engine(uri, echo=False)
    print("Engine created. Attempting connect() ...")
    with engine.connect() as conn:
        r = conn.execute(text("SELECT 1"))
        print("SQL executed OK, result:", list(r))
    print("SQLAlchemy connect succeeded.")
except Exception as e:
    print("SQLAlchemy connect FAILED:")
    traceback.print_exc()
