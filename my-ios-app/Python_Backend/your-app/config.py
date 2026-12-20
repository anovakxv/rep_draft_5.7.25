import os
from dotenv import load_dotenv

load_dotenv()


def normalize_db_url(url):
    """Pin the Postgres driver to psycopg2 (the one in requirements.txt).

    SQLAlchemy 2.1 changed the default driver for plain postgresql:// URLs to psycopg (v3),
    which isn't installed, so an unpinned install of 2.1 would break every DB query.
    Naming the driver explicitly works on SQLAlchemy 2.0 and 2.1. Also accepts the legacy
    postgres:// scheme some hosts hand out.
    """
    if not url:
        return url
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', '')
    SQLALCHEMY_DATABASE_URI = normalize_db_url(os.getenv('DATABASE_URL', 'sqlite:///test.db'))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.getenv('JWT_SECRET', '')
    PASS_SALT = os.getenv('PASS_SALT', '')
    JWT_TOKEN_LOCATION = ["headers"]
    JWT_HEADER_NAME = "Authorization"
    JWT_HEADER_TYPE = "Bearer"