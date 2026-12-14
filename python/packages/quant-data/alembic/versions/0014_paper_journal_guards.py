"""Prevent SQL replacement of existing prospective paper journal entries."""

from quant_data.migration_triggers import drop_trigger, reject_change

revision = "0014_paper_journal_guards"
down_revision = "0013_model_review_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    reject_change(
        "research_paper_events_no_replace",
        "research_paper_events",
        "INSERT",
        "research paper evidence is retained",
        when="""EXISTS (
            SELECT 1 FROM research_paper_events WHERE session_id=NEW.session_id AND sequence=NEW.sequence
        )
        """,
    )


def downgrade() -> None:
    drop_trigger("research_paper_events_no_replace", "research_paper_events")
