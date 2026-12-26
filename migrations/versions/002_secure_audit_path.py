"""Pin the audit trigger's schema lookup path."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    # Keep the temporary schema last so it cannot shadow organizations.
    op.execute(
        "ALTER FUNCTION public.immutable_event() "
        "SET search_path TO pg_catalog, public, pg_temp"
    )


def downgrade():
    op.execute("ALTER FUNCTION public.immutable_event() RESET search_path")
