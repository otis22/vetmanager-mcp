"""Preserve private feedback replies across application versions."""

from alembic import op
import sqlalchemy as sa

revision = "20261230_000037"
down_revision = "20261226_000036"
branch_labels = None
depends_on = None


def _postgres_guards() -> None:
    op.execute("""
        CREATE FUNCTION feedback_guard_report() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.reply IS NOT NULL OR NEW.held_reply IS NOT NULL OR NEW.reply_sequence <> 0 THEN
                    RAISE EXCEPTION 'Feedback reports must start without a public reply';
                END IF;
                RETURN NEW;
            END IF;
            IF NEW.account_id IS DISTINCT FROM OLD.account_id
                OR NEW.reply_row_key IS DISTINCT FROM OLD.reply_row_key
                OR NEW.held_reply IS DISTINCT FROM OLD.held_reply
                OR (OLD.reply_origin IS NULL AND NEW.reply_origin IS NOT NULL AND NEW.reply_origin <> 'reviewed_legacy')
                OR (OLD.reply_origin IS NOT NULL AND NEW.reply_origin IS DISTINCT FROM OLD.reply_origin)
                OR (OLD.reply_origin IS NOT NULL
                    AND NEW.reply_origin_evidence IS DISTINCT FROM OLD.reply_origin_evidence)
            THEN
                RAISE EXCEPTION 'Feedback author binding is immutable';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER feedback_guard_report
        BEFORE INSERT OR UPDATE ON agent_feedback_reports
        FOR EACH ROW EXECUTE FUNCTION feedback_guard_report()
    """)
    op.execute("""
        CREATE FUNCTION feedback_guard_projection() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF pg_trigger_depth() = 1 THEN
                RAISE EXCEPTION 'Feedback replies require the history writer';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER feedback_guard_projection
        BEFORE UPDATE OF reply, reply_sequence ON agent_feedback_reports
        FOR EACH ROW EXECUTE FUNCTION feedback_guard_projection()
    """)
    op.execute("""
        CREATE FUNCTION feedback_project_reply() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_TABLE_NAME = 'agent_feedback_replies' THEN
                UPDATE agent_feedback_reports
                SET reply = NEW.body, reply_sequence = NEW.position
                WHERE id = NEW.feedback_id AND account_id IS NOT NULL
                    AND reply_origin IS NOT NULL AND NEW.position = reply_sequence + 1;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Feedback reply projection rejected';
                END IF;
            ELSIF OLD.reply_origin IS NULL AND NEW.reply_origin = 'reviewed_legacy' THEN
                UPDATE agent_feedback_reports SET reply = NEW.held_reply WHERE id = NEW.id;
            END IF;
            RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER feedback_project_reviewed_author
        AFTER UPDATE OF reply_origin ON agent_feedback_reports
        FOR EACH ROW EXECUTE FUNCTION feedback_project_reply()
    """)
    op.execute("""
        CREATE TRIGGER feedback_project_reply
        AFTER INSERT ON agent_feedback_replies
        FOR EACH ROW EXECUTE FUNCTION feedback_project_reply()
    """)
    op.execute("""
        CREATE FUNCTION feedback_guard_history() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' OR EXISTS (
                SELECT 1 FROM agent_feedback_reports WHERE id = OLD.feedback_id
            ) THEN
                RAISE EXCEPTION 'Feedback history is append-only while the report exists';
            END IF;
            RETURN OLD;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER feedback_guard_history
        BEFORE UPDATE OR DELETE ON agent_feedback_replies
        FOR EACH ROW EXECUTE FUNCTION feedback_guard_history()
    """)


def upgrade() -> None:
    postgres = op.get_context().dialect.name == "postgresql"
    row_default = sa.text("gen_random_uuid()::text") if postgres else None
    with op.batch_alter_table("agent_feedback_reports") as batch:
        batch.add_column(sa.Column("reply_row_key", sa.String(36), server_default=row_default))
        batch.add_column(sa.Column("reply_origin", sa.String(20)))
        batch.add_column(sa.Column("reply_origin_evidence", sa.String(128)))
        batch.add_column(sa.Column("held_reply", sa.Text()))
        batch.add_column(sa.Column("reply_sequence", sa.Integer(), nullable=False, server_default="0"))
        batch.create_unique_constraint("uq_feedback_reply_row_key", ["reply_row_key"])
        batch.create_check_constraint(
            "ck_feedback_reply_origin",
            "(reply_origin IS NULL AND reply_origin_evidence IS NULL) OR "
            "(account_id IS NOT NULL AND reply_origin IS NOT NULL AND ("
            "(reply_origin IN ('web', 'bearer', 'oauth') AND reply_origin_evidence IS NULL) OR "
            "(reply_origin = 'reviewed_legacy' AND reply_origin_evidence IS NOT NULL)))",
        )
    op.execute("UPDATE agent_feedback_reports SET held_reply = reply, reply = NULL WHERE reply IS NOT NULL")
    op.create_table(
        "agent_feedback_replies",
        sa.Column("operation_id", sa.String(36), primary_key=True),
        sa.Column("feedback_id", sa.Integer(), sa.ForeignKey("agent_feedback_reports.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(8), nullable=False),
        sa.Column("result_version", sa.String(128), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("operator", sa.String(128), nullable=False),
        sa.Column("storage_epoch", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("feedback_id", "position", name="uq_feedback_reply_position"),
        sa.UniqueConstraint("feedback_id", "phase", "result_version", name="uq_feedback_reply_result"),
        sa.CheckConstraint("phase IN ('triage', 'release')", name="ck_feedback_reply_phase"),
    )
    if postgres:
        _postgres_guards()


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("""
        SELECT EXISTS (SELECT 1 FROM agent_feedback_replies) OR EXISTS (
            SELECT 1 FROM agent_feedback_reports WHERE held_reply IS NOT NULL OR reply_origin IS NOT NULL
        )
    """)):
        raise RuntimeError("Preserve feedback history and roll back the application with the schema in place")
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP TRIGGER feedback_project_reply ON agent_feedback_replies")
        op.execute("DROP TRIGGER feedback_guard_history ON agent_feedback_replies")
        for trigger in ("feedback_project_reviewed_author", "feedback_guard_projection", "feedback_guard_report"):
            op.execute(f"DROP TRIGGER {trigger} ON agent_feedback_reports")
        for function in ("feedback_project_reply", "feedback_guard_projection", "feedback_guard_report",
                         "feedback_guard_history"):
            op.execute(f"DROP FUNCTION {function}()")
    op.drop_table("agent_feedback_replies")
    with op.batch_alter_table("agent_feedback_reports") as batch:
        batch.drop_constraint("ck_feedback_reply_origin", type_="check")
        batch.drop_constraint("uq_feedback_reply_row_key", type_="unique")
        batch.drop_column("reply_sequence")
        batch.drop_column("held_reply")
        batch.drop_column("reply_origin_evidence")
        batch.drop_column("reply_origin")
        batch.drop_column("reply_row_key")
