import os

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database.base import Base  # noqa: F401 - retain existing metadata imports

_testing = os.environ.get("WAREHOUSE_TEST_MODE") == "1"
_expected_user = "warehouse_test" if _testing else "warehouse_app"
if settings.DB_USER != _expected_user:
    raise RuntimeError("Configure the dedicated MySQL account for this process.")

# Construct MySQL connection URL
DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=settings.DB_USER,
    password=settings.DB_PASSWORD,
    host=settings.DB_HOST,
    port=settings.DB_PORT,
    database=settings.DB_NAME,
    query={"charset": "utf8mb4"},
)


# Initialize SQLAlchemy engine
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    hide_parameters=True,
    pool_recycle=3600,
)


@event.listens_for(engine, "connect")
def verify_identity(connection, _record):
    """Reject an unexpected authenticated account before opening any session."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT CURRENT_USER(), DATABASE(), CURRENT_ROLE()")
        identity, name, role = cursor.fetchone()
        if (
            identity.split("@", 1)[0] != _expected_user
            or name != DATABASE_URL.database
            or role != "NONE"
            or (_testing and identity != "warehouse_test@127.0.0.1")
        ):
            raise RuntimeError("Unexpected MySQL identity, role or database.")
        cursor.execute("SHOW GRANTS")
        for (grant,) in cursor.fetchall():
            if grant.startswith("GRANT USAGE ON *.* TO "):
                continue
            rights, _, target = grant.partition(" ON ")
            if (
                "GRANT OPTION" in grant
                or not target.startswith(f"`{name}`.`")
                or any(
                    p.strip().split()[0] not in {"SELECT", "INSERT", "UPDATE", "DELETE"}
                    for p in rights.removeprefix("GRANT ").split(",")
                )
            ):
                raise RuntimeError("MySQL privileges exceed this process's data scope.")


# Database session factory
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


# Database session dependency
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
