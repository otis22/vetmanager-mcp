"""Add private access and reply storage for guest feedback."""

from alembic import op
import sqlalchemy as sa

revision = "20270102_000038"
down_revision = "20261230_000037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guest_feedback_tickets",
        sa.Column("report_row_key", sa.String(36),
                  sa.ForeignKey("agent_feedback_reports.reply_row_key", ondelete="CASCADE"), primary_key=True),
        sa.Column("region", sa.String(2), nullable=False),
        sa.Column("topic", sa.String(16), nullable=False),
        sa.Column("intent_nonce", sa.String(64), nullable=False),
        sa.Column("payload_mac", sa.String(64), nullable=False),
        sa.Column("secret_verifier", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reply", sa.Text()),
        sa.Column("reply_operation", sa.String(36)),
        sa.Column("reply_epoch", sa.String(36)),
        sa.Column("reply_approval", sa.String(64)),
        sa.CheckConstraint("region = 'ru' AND topic IN ('login', 'connection')", name="ck_guest_feedback_topic"),
        sa.CheckConstraint(
            "(reply IS NULL AND reply_operation IS NULL AND reply_epoch IS NULL AND reply_approval IS NULL) OR "
            "(reply IS NOT NULL AND reply_operation IS NOT NULL AND reply_epoch IS NOT NULL AND reply_approval IS NOT NULL)",
            name="ck_guest_feedback_reply",
        ),
        sa.UniqueConstraint("intent_nonce", name="uq_guest_feedback_intent"),
        sa.UniqueConstraint("reply_operation", name="uq_guest_feedback_operation"),
    )
    op.create_index("ix_guest_feedback_tickets_expires_at", "guest_feedback_tickets", ["expires_at"])
    if op.get_context().dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION guard_guest_feedback_binding() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    IF NEW.reply IS NOT NULL OR NOT EXISTS (
                        SELECT 1 FROM agent_feedback_reports
                        WHERE reply_row_key = NEW.report_row_key AND source = 'human'
                          AND account_id IS NULL AND bearer_token_id IS NULL AND reply_origin IS NULL
                    ) THEN
                        RAISE EXCEPTION 'Guest feedback requires an ownerless human report and an empty reply';
                    END IF;
                    RETURN NEW;
                END IF;
                IF TG_OP = 'DELETE' THEN
                    IF EXISTS (SELECT 1 FROM agent_feedback_reports WHERE reply_row_key = OLD.report_row_key) THEN
                        RAISE EXCEPTION 'Guest feedback binding belongs to an existing report';
                    END IF;
                    RETURN OLD;
                END IF;
                IF ROW(NEW.report_row_key, NEW.region, NEW.topic, NEW.intent_nonce, NEW.payload_mac,
                       NEW.secret_verifier, NEW.expires_at) IS DISTINCT FROM
                   ROW(OLD.report_row_key, OLD.region, OLD.topic, OLD.intent_nonce, OLD.payload_mac,
                       OLD.secret_verifier, OLD.expires_at)
                    OR OLD.reply IS NOT NULL OR NEW.reply IS NULL OR OLD.expires_at <= now() THEN
                    RAISE EXCEPTION 'Guest feedback binding and saved reply are immutable';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER guard_guest_feedback_binding
            BEFORE INSERT OR UPDATE OR DELETE ON guest_feedback_tickets
            FOR EACH ROW EXECUTE FUNCTION guard_guest_feedback_binding()
        """)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM guest_feedback_tickets)")):
        raise RuntimeError("Preserve guest tickets and roll back the application with the schema in place")
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP TRIGGER guard_guest_feedback_binding ON guest_feedback_tickets")
        op.execute("DROP FUNCTION guard_guest_feedback_binding()")
    op.drop_table("guest_feedback_tickets")
