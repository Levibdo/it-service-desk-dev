from alembic import context

from app.database import database_engine
from app.models import Base

with database_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
