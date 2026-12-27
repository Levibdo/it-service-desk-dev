"""Esquema inicial congelado para PostgreSQL 16."""
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE categories (
            id BIGINT GENERATED ALWAYS AS IDENTITY CHECK (id > 0),
            name VARCHAR(120) NOT NULL,
            active BOOLEAN DEFAULT true NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT valid_name CHECK (length(name) >= 1 AND name = btrim(name) AND name !~ '[[:cntrl:]]' AND name ~ '[^[:space:]]'),
            UNIQUE (name)
        )
    """)
    op.execute("""
        CREATE TABLE sla_policies (
            priority VARCHAR(2) NOT NULL,
            response_minutes INTEGER NOT NULL,
            resolution_minutes INTEGER NOT NULL,
            PRIMARY KEY (priority),
            CONSTRAINT sla_priority CHECK (priority IN ('P1','P2','P3','P4')),
            CONSTRAINT sla_minutes CHECK (response_minutes > 0 AND resolution_minutes >= response_minutes)
        )
    """)
    op.execute("""
        CREATE TABLE users (
            id BIGINT GENERATED ALWAYS AS IDENTITY CHECK (id > 0),
            name VARCHAR(120) NOT NULL,
            role VARCHAR(10) NOT NULL,
            active BOOLEAN DEFAULT true NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT valid_name CHECK (length(name) >= 1 AND name = btrim(name) AND name !~ '[[:cntrl:]]' AND name ~ '[^[:space:]]'),
            CONSTRAINT user_role CHECK (role IN ('requester','technician','admin'))
        )
    """)
    op.execute("""
        CREATE TABLE tickets (
            id BIGINT GENERATED ALWAYS AS IDENTITY CHECK (id > 0),
            title VARCHAR(120) NOT NULL,
            description VARCHAR(2000) NOT NULL,
            requester_id BIGINT NOT NULL,
            technician_id BIGINT,
            category_id BIGINT NOT NULL,
            priority VARCHAR(2) NOT NULL,
            status VARCHAR(11) NOT NULL,
            created_at TIMESTAMP(0) WITH TIME ZONE NOT NULL,
            response_due_at TIMESTAMP(0) WITH TIME ZONE NOT NULL,
            resolution_due_at TIMESTAMP(0) WITH TIME ZONE NOT NULL,
            started_at TIMESTAMP(0) WITH TIME ZONE,
            resolved_at TIMESTAMP(0) WITH TIME ZONE,
            closed_at TIMESTAMP(0) WITH TIME ZONE,
            PRIMARY KEY (id),
            CONSTRAINT valid_title CHECK (length(title) >= 5 AND title = btrim(title) AND title !~ '[[:cntrl:]]' AND title ~ '[^[:space:]]'),
            CONSTRAINT valid_description CHECK (length(description) >= 10 AND description = btrim(description) AND description !~ '[[:cntrl:]]' AND description ~ '[^[:space:]]'),
            CONSTRAINT ticket_status CHECK (status IN ('open','triaged','assigned','in_progress','resolved','closed')),
            CONSTRAINT ticket_milestones CHECK ((technician_id IS NULL) = (status IN ('open','triaged')) AND (started_at IS NOT NULL) = (status IN ('in_progress','resolved','closed')) AND (resolved_at IS NOT NULL) = (status IN ('resolved','closed')) AND (closed_at IS NOT NULL) = (status = 'closed')),
            CONSTRAINT ticket_deadlines CHECK (created_at < response_due_at AND response_due_at <= resolution_due_at),
            CONSTRAINT ticket_chronology CHECK (started_at >= created_at AND resolved_at >= started_at AND closed_at >= resolved_at),
            FOREIGN KEY(requester_id) REFERENCES users (id),
            FOREIGN KEY(technician_id) REFERENCES users (id),
            FOREIGN KEY(category_id) REFERENCES categories (id),
            FOREIGN KEY(priority) REFERENCES sla_policies (priority)
        )
    """)
    op.execute("""
        CREATE INDEX ix_queue ON tickets (created_at, id)
    """)
    op.execute("""
        CREATE INDEX ix_requester_queue ON tickets (requester_id, created_at, id)
    """)
    op.execute("""
        CREATE INDEX ix_technician_queue ON tickets (technician_id, created_at, id)
    """)
    op.execute("""
        CREATE INDEX ix_tickets_category_id ON tickets (category_id)
    """)
    op.execute("""
        CREATE INDEX ix_tickets_priority ON tickets (priority)
    """)
    op.execute("""
        CREATE INDEX ix_tickets_status ON tickets (status)
    """)
    op.execute("""
        CREATE TABLE ticket_events (
            ticket_id BIGINT NOT NULL,
            sequence INTEGER NOT NULL,
            actor_id BIGINT NOT NULL,
            technician_id BIGINT,
            action VARCHAR(8) NOT NULL,
            reason VARCHAR(500),
            at TIMESTAMP(0) WITH TIME ZONE NOT NULL,
            PRIMARY KEY (ticket_id, sequence),
            CONSTRAINT valid_reason CHECK (length(reason) >= 5 AND reason = btrim(reason) AND reason !~ '[[:cntrl:]]' AND reason ~ '[^[:space:]]'),
            CONSTRAINT event_action CHECK (action IN ('create','triage','assign','reassign','start','resolve','close')),
            CONSTRAINT event_fields CHECK (sequence > 0 AND (sequence = 1) = (action = 'create') AND (reason IS NULL) = (action = 'create') AND (technician_id IS NOT NULL) = (action IN ('assign','reassign'))),
            FOREIGN KEY(ticket_id) REFERENCES tickets (id),
            FOREIGN KEY(actor_id) REFERENCES users (id),
            FOREIGN KEY(technician_id) REFERENCES users (id)
        )
    """)
    op.execute("""
        CREATE INDEX ix_ticket_events_actor_id ON ticket_events (actor_id)
    """)
    op.execute("""
        INSERT INTO sla_policies VALUES
        ('P1',15,120), ('P2',60,480), ('P3',240,1440), ('P4',480,2880)
    """)
    op.execute("GRANT SELECT ON sla_policies TO desk_api")


def downgrade():
    op.drop_table("ticket_events")
    op.drop_table("tickets")
    op.drop_table("sla_policies")
    op.drop_table("users")
    op.drop_table("categories")
