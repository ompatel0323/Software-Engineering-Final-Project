import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class conf:
    db_host = os.getenv("DB_HOST", "localhost")
    db_name = os.getenv("DB_NAME", "restaurant_api")
    db_port = int(os.getenv("DB_PORT", "3306"))
    db_user = os.getenv("DB_USER", "root")
    db_password = os.getenv("DB_PASSWORD", "")
    app_host = os.getenv("APP_HOST", "localhost")
    app_port = int(os.getenv("APP_PORT", "8000"))

    @classmethod
    def sqlalchemy_database_url(cls):
        return (
            f"mysql+pymysql://{quote_plus(cls.db_user)}:{quote_plus(cls.db_password)}@"
            f"{cls.db_host}:{cls.db_port}/{cls.db_name}?charset=utf8mb4"
        )
