"""Durable bounded demo cleanup leases and retry state."""

from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""
        ALTER TABLE organizations
            ADD COLUMN cleanup_after timestamptz,
            ADD COLUMN cleanup_lease uuid,
            ADD COLUMN cleanup_attempts integer NOT NULL DEFAULT 0,
            ADD COLUMN cleanup_cursor uuid;
        CREATE INDEX demo_cleanup_due ON organizations (expires_at, cleanup_after)
            WHERE expires_at IS NOT NULL;
    """)


def downgrade():
    op.execute("""
        DROP INDEX demo_cleanup_due;
        ALTER TABLE organizations
            DROP COLUMN cleanup_after,
            DROP COLUMN cleanup_lease,
            DROP COLUMN cleanup_attempts,
            DROP COLUMN cleanup_cursor;
    """)
