from pathlib import Path
import os
import sys

from alembic import command
from alembic.config import Config


ROOT = Path(__file__).resolve().parents[1]
LIB_DIR = ROOT / "lib"
sys.path.insert(0, str(LIB_DIR))

TEST_DB_PATH = ROOT / "messaging_service_test.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["ALEMBIC_INI_PATH"] = str((ROOT / "alembic.ini").resolve())
os.environ["INTERNAL_SERVICE_TOKEN"] = "test-service-token"
os.environ["REDIS_URL"] = ""
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["RELATION_ACCESS_CACHE_TTL_SECONDS"] = "0"

alembic_cfg = Config(os.environ["ALEMBIC_INI_PATH"])
alembic_cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
command.upgrade(alembic_cfg, "head")
