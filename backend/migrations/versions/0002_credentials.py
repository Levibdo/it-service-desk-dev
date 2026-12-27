"""Credenciais separadas para preservar perfis existentes sem criar senhas."""
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("""
        CREATE TABLE credentials (
            user_id BIGINT PRIMARY KEY REFERENCES users(id),
            username VARCHAR(40) NOT NULL UNIQUE,
            password_hash VARCHAR NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            CONSTRAINT credential_username CHECK (username ~ '^[a-z0-9_]{3,40}$'),
            CONSTRAINT credential_hash CHECK (password_hash LIKE '$argon2id$%'),
            CONSTRAINT credential_version CHECK (version > 0)
        )
    """)
    op.execute("GRANT SELECT, INSERT (name, role, active), UPDATE (name, role, active) ON users TO desk_api")
    op.execute("""GRANT SELECT, INSERT (user_id, username, password_hash),
               UPDATE (password_hash, version) ON credentials TO desk_api""")
    op.execute("GRANT SELECT (technician_id, status) ON tickets TO desk_api")


def downgrade():
    op.execute("REVOKE SELECT (technician_id, status) ON tickets FROM desk_api")
    op.execute("REVOKE SELECT, INSERT (name, role, active), UPDATE (name, role, active) ON users FROM desk_api")
    op.drop_table("credentials")
