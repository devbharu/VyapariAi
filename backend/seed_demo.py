"""python seed_demo.py  -> load demo products and customers into the configured database."""
from vyapari.config import Settings
from vyapari.db.database import Database
from vyapari.db.seed import seed

db = Database(Settings.from_env().db_path)
db.initialise()
seed(db)
print(f"Seeded {db.path}")
