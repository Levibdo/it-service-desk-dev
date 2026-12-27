import os

from sqlalchemy import URL, create_engine
from sqlalchemy.pool import NullPool


def database_engine():
    password = os.environ.get("DB_PASSWORD")
    if not password:
        raise ValueError("Defina DB_PASSWORD.")
    url = URL.create("postgresql+psycopg", host="db", database=os.environ["DB_NAME"],
                     username=os.environ["DB_USER"], password=password)
    return create_engine(url, hide_parameters=True, poolclass=NullPool,
                         connect_args={"connect_timeout": 3, "options": "-c timezone=UTC"})
