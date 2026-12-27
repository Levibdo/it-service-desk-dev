"""Permitir registrar marcos e consultar eventos sem alterar o histórico."""
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("GRANT UPDATE (started_at, resolved_at, closed_at) ON tickets TO desk_api")
    op.execute("GRANT SELECT (actor_id, action, at, technician_id, reason) ON ticket_events TO desk_api")


def downgrade():
    op.execute("REVOKE SELECT (actor_id, action, at, technician_id, reason) ON ticket_events FROM desk_api")
    op.execute("REVOKE UPDATE (started_at, resolved_at, closed_at) ON tickets FROM desk_api")
