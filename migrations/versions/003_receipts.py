"""Append-only receipt quantities for independent three-way matching."""

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""
        CREATE TABLE receipts (
            organization_id uuid NOT NULL,
            reference text NOT NULL,
            po text NOT NULL,
            sku text NOT NULL,
            received_on date NOT NULL,
            quantity numeric NOT NULL CHECK (quantity > 0),
            PRIMARY KEY (organization_id, reference, po, sku),
            FOREIGN KEY (organization_id, po, sku)
                REFERENCES purchase_order_lines (organization_id, number, sku)
                ON DELETE CASCADE
        );
        CREATE INDEX receipts_po ON receipts (organization_id, po, sku);
        ALTER TABLE receipts ENABLE ROW LEVEL SECURITY;
    """)


def downgrade():
    op.execute("DROP TABLE receipts")
