"""Dual-control bank account changes, isolated per organization."""

from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""
        CREATE TABLE supplier_bank_changes (
            organization_id uuid NOT NULL,
            id uuid DEFAULT gen_random_uuid(),
            supplier text NOT NULL,
            old_iban text,
            new_iban text NOT NULL,
            requested_by text NOT NULL,
            request_reason text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
            decided_by text,
            decision_reason text,
            decided_at timestamptz,
            PRIMARY KEY (organization_id,id),
            FOREIGN KEY (organization_id,supplier) REFERENCES suppliers (organization_id,name) ON DELETE CASCADE
        );
        CREATE UNIQUE INDEX supplier_one_pending_bank_change ON supplier_bank_changes (organization_id,supplier) WHERE status='pending';
        ALTER TABLE supplier_bank_changes ENABLE ROW LEVEL SECURITY;
    """)


def downgrade():
    op.execute("DROP TABLE supplier_bank_changes")
