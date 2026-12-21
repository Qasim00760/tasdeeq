"""Organization is the boundary for all business data."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE organizations (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL,
        expires_at timestamptz, demo_key text UNIQUE, deleting boolean DEFAULT false);
    CREATE TABLE memberships (
        organization_id uuid REFERENCES organizations ON DELETE CASCADE,
        actor text NOT NULL, label text NOT NULL,
        role text CHECK(role IN ('admin','clerk','approver')) NOT NULL,
        PRIMARY KEY(organization_id,actor));
    CREATE TABLE sessions (
        token_hash text PRIMARY KEY, organization_id uuid NOT NULL, actor text NOT NULL,
        expires_at timestamptz NOT NULL,
        FOREIGN KEY(organization_id,actor) REFERENCES memberships ON DELETE CASCADE);
    CREATE TABLE rate_limits (key text PRIMARY KEY, count int NOT NULL, expires_at timestamptz NOT NULL);
    CREATE TABLE settings (
        organization_id uuid PRIMARY KEY REFERENCES organizations ON DELETE CASCADE,
        config jsonb NOT NULL DEFAULT '{}');
    CREATE TABLE suppliers (
        organization_id uuid REFERENCES organizations ON DELETE CASCADE,
        name text NOT NULL, country text NOT NULL, tax_number text, iban text,
        PRIMARY KEY(organization_id,name));
    CREATE TABLE purchase_orders (
        organization_id uuid REFERENCES organizations ON DELETE CASCADE,
        number text NOT NULL, supplier text NOT NULL, currency text NOT NULL,
        PRIMARY KEY(organization_id,number),
        FOREIGN KEY(organization_id,supplier) REFERENCES suppliers);
    CREATE TABLE purchase_order_lines (
        organization_id uuid NOT NULL, number text NOT NULL, sku text NOT NULL,
        description text NOT NULL, quantity numeric NOT NULL, price numeric NOT NULL,
        PRIMARY KEY(organization_id,number,sku),
        FOREIGN KEY(organization_id,number) REFERENCES purchase_orders ON DELETE CASCADE);
    CREATE TABLE documents (
        organization_id uuid REFERENCES organizations ON DELETE CASCADE, id uuid DEFAULT gen_random_uuid(),
        name text NOT NULL, mime text NOT NULL, digest text NOT NULL, pages int NOT NULL,
        PRIMARY KEY(organization_id,id));
    CREATE TABLE invoices (
        organization_id uuid NOT NULL, id uuid NOT NULL, uploader text NOT NULL,
        created timestamptz DEFAULT now(), processed timestamptz, approved_at timestamptz,
        version integer NOT NULL DEFAULT 1,
        status text NOT NULL DEFAULT 'queued' CHECK(status IN
        ('queued','processing','needs_review','ready_for_approval','approved','rejected','exported','failed')),
        fields jsonb NOT NULL DEFAULT '{}', total numeric, currency text, detail jsonb DEFAULT '{}',
        overrides jsonb DEFAULT '{}', failure text,
        PRIMARY KEY(organization_id,id),
        FOREIGN KEY(organization_id,id) REFERENCES documents ON DELETE CASCADE);
    CREATE INDEX invoice_queue ON invoices (organization_id,status,created);
    CREATE TABLE invoice_lines (
        organization_id uuid NOT NULL, invoice_id uuid NOT NULL, position int NOT NULL,
        fields jsonb NOT NULL, quantity numeric, unit_price numeric, line_total numeric,
        po text, po_sku text,
        PRIMARY KEY(organization_id,invoice_id,position),
        FOREIGN KEY(organization_id,invoice_id) REFERENCES invoices ON DELETE CASCADE);
    CREATE TABLE field_evidence (
        organization_id uuid NOT NULL, invoice_id uuid NOT NULL, field text NOT NULL,
        evidence jsonb NOT NULL, PRIMARY KEY(organization_id,invoice_id,field),
        FOREIGN KEY(organization_id,invoice_id) REFERENCES invoices ON DELETE CASCADE);
    CREATE TABLE check_results (
        organization_id uuid NOT NULL, invoice_id uuid NOT NULL, code text NOT NULL,
        severity text NOT NULL, message text NOT NULL, facts jsonb NOT NULL,
        FOREIGN KEY(organization_id,invoice_id) REFERENCES invoices ON DELETE CASCADE);
    CREATE TABLE approvals (
        organization_id uuid NOT NULL, invoice_id uuid NOT NULL, actor text NOT NULL,
        comment text NOT NULL, created timestamptz DEFAULT now(),
        PRIMARY KEY(organization_id,invoice_id,actor),
        FOREIGN KEY(organization_id,invoice_id) REFERENCES invoices ON DELETE CASCADE);
    CREATE TABLE jobs (
        organization_id uuid NOT NULL, invoice_id uuid NOT NULL, kind text DEFAULT 'read',
        available timestamptz DEFAULT now(), lease uuid, attempts int DEFAULT 0, phase text DEFAULT 'queued',
        PRIMARY KEY(organization_id,invoice_id,kind),
        FOREIGN KEY(organization_id,invoice_id) REFERENCES invoices ON DELETE CASCADE);
    CREATE INDEX jobs_due ON jobs(available);
    CREATE TABLE ai_runs (
        organization_id uuid NOT NULL, invoice_id uuid NOT NULL, created timestamptz DEFAULT now(),
        provider text NOT NULL, model text NOT NULL, prompt_version text NOT NULL,
        tokens jsonb, latency_ms int, cost numeric, outcome text,
        FOREIGN KEY(organization_id,invoice_id) REFERENCES invoices ON DELETE CASCADE);
    CREATE TABLE exports (
        organization_id uuid REFERENCES organizations ON DELETE CASCADE,
        key text NOT NULL, format text NOT NULL, ids jsonb NOT NULL,
        data bytea NOT NULL, created timestamptz DEFAULT now(), PRIMARY KEY(organization_id,key));
    CREATE TABLE audit_events (
        organization_id uuid REFERENCES organizations ON DELETE CASCADE, invoice_id uuid,
        id bigint GENERATED ALWAYS AS IDENTITY, created timestamptz DEFAULT clock_timestamp(),
        actor text NOT NULL, action text NOT NULL, old_value jsonb, new_value jsonb, reason text,
        PRIMARY KEY(organization_id,id));
    CREATE INDEX audit_history ON audit_events(organization_id,invoice_id);
    CREATE FUNCTION immutable_event() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP = 'DELETE' AND pg_trigger_depth() > 1 AND NOT EXISTS
        (SELECT 1 FROM organizations WHERE id=OLD.organization_id) THEN RETURN OLD; END IF;
        RAISE EXCEPTION 'History is append only';
    END $$;
    CREATE TRIGGER history_guard BEFORE DELETE OR UPDATE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION immutable_event();
    CREATE TRIGGER history_truncate BEFORE TRUNCATE ON audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION immutable_event();
    DO $$ DECLARE t text; BEGIN
        FOREACH t IN ARRAY ARRAY['organizations','memberships','sessions','rate_limits','settings',
        'suppliers','purchase_orders','purchase_order_lines','documents','invoices','invoice_lines',
        'field_evidence','check_results','approvals','jobs','ai_runs','exports','audit_events'] LOOP
            EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
        END LOOP;
    END $$;
    """)
