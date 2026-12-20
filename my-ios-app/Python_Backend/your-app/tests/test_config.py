"""Config guards that protect production boot."""
from config import normalize_db_url


def test_postgres_urls_pin_psycopg2():
    # SQLAlchemy 2.1 defaults plain postgresql:// to psycopg v3, which isn't installed.
    assert normalize_db_url("postgresql://u:p@h:5432/db") == "postgresql+psycopg2://u:p@h:5432/db"
    assert normalize_db_url("postgres://u:p@h/db") == "postgresql+psycopg2://u:p@h/db"


def test_other_urls_untouched():
    assert normalize_db_url("postgresql+psycopg2://u@h/db") == "postgresql+psycopg2://u@h/db"
    assert normalize_db_url("sqlite:///test.db") == "sqlite:///test.db"
    assert normalize_db_url("sqlite://") == "sqlite://"
    assert normalize_db_url("") == ""
    assert normalize_db_url(None) is None
