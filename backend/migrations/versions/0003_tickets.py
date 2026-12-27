"""Categorias iniciais e privilégios de cadastro, sem DELETE."""
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("""
        INSERT INTO categories(name) VALUES ('Acesso'), ('Rede'), ('Equipamento'), ('Software')
        ON CONFLICT (name) DO NOTHING
    """)
    # FOR SHARE exige também UPDATE em pelo menos uma coluna.
    op.execute("GRANT SELECT, UPDATE (active) ON categories TO desk_api")
    op.execute("""
        GRANT SELECT, UPDATE (status, technician_id),
        INSERT (title, description, requester_id, category_id, priority, status,
                created_at, response_due_at, resolution_due_at)
        ON tickets TO desk_api
    """)
    op.execute("GRANT SELECT (ticket_id, sequence), INSERT ON ticket_events TO desk_api")


def downgrade():
    # Preservar categorias que podem já existir ou estar referenciadas.
    op.execute("REVOKE SELECT, UPDATE (active) ON categories FROM desk_api")
    op.execute("REVOKE ALL PRIVILEGES ON tickets, ticket_events FROM desk_api")
    op.execute("GRANT SELECT (technician_id, status) ON tickets TO desk_api")
