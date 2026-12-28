"""Add moderated publication queue and widen external payment identifiers.

Revision ID: f7a8b9c0d1e2
Revises: e1f2a3b4c5d6
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "f7a8b9c0d1e2"
down_revision = "e1f2a3b4c5d6"
branch_labels = None
depends_on = None

# (review kind, table, object identifier, owner). Static identifiers only.
CONTENT = (
    ("story", "stories", "public_id", "author_id"),
    ("story_comment", "story_comments", "id", "author_id"),
    ("video", "video_posts", "public_id", "author_id"),
    ("event", "events", "public_id", "organizer_id"),
    ("question", "questions", "public_id", "author_id"),
    ("answer", "answers", "public_id", "author_id"),
    ("channel", "channels", "public_id", "owner_id"),
    ("channel_post", "channel_posts", "id", "author_id"),
    ("lost", "lost_reports", "public_id", "reporter_id"),
)
REPORT_TYPES = (
    "listing",
    "animal",
    "message",
    "user",
    "place",
    "organization",
    "service",
    "shop",
    "product",
    *[item[0] for item in CONTENT],
)


def upgrade() -> None:
    # Earlier Telegram login incorrectly inferred MFA verification from enrollment.
    # Do not grandfather any old session verification markers.
    op.execute(sa.text("UPDATE sessions SET mfa_verified_at = NULL"))
    op.alter_column("payment_orders", "provider_payment_id", type_=sa.String(255))
    op.alter_column("refunds", "provider_refund_id", type_=sa.String(255))
    op.create_table(
        "content_reviews",
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("target_public_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("reason", sa.String(1000), nullable=False, server_default=""),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("target_type", "target_public_id"),
        sa.CheckConstraint(
            "status in ('pending','approved','rejected')",
            name=op.f("ck_content_reviews_status_valid"),
        ),
    )
    op.create_index(
        "ix_content_reviews_status_updated", "content_reviews", ["status", "updated_at"]
    )
    op.create_index("ix_content_reviews_owner", "content_reviews", ["owner_id"])
    # Existing content is not assumed reviewed; queue it before enabling production publishing.
    reviews = sa.table(
        "content_reviews",
        sa.column("target_type"),
        sa.column("target_public_id"),
        sa.column("owner_id"),
    )
    for kind, table, public_id, owner in CONTENT:
        source = sa.table(table, sa.column(public_id), sa.column(owner))
        op.execute(
            reviews.insert().from_select(
                ["target_type", "target_public_id", "owner_id"],
                sa.select(sa.literal(kind), source.c[public_id], source.c[owner]),
            )
        )
    op.drop_constraint(op.f("ck_reports_target_type_valid"), "reports", type_="check")
    choices = ",".join(f"'{kind}'" for kind in REPORT_TYPES)
    op.create_check_constraint(
        op.f("ck_reports_target_type_valid"), "reports", f"target_type in ({choices})"
    )


def downgrade() -> None:
    # Keep records; refuse an unsafe downgrade rather than deleting reports or truncating IDs.
    op.drop_constraint(op.f("ck_reports_target_type_valid"), "reports", type_="check")
    op.create_check_constraint(
        op.f("ck_reports_target_type_valid"),
        "reports",
        "target_type in ('listing','animal','message','user')",
    )
    op.drop_table("content_reviews")
    op.alter_column("refunds", "provider_refund_id", type_=sa.String(120))
    op.alter_column("payment_orders", "provider_payment_id", type_=sa.String(120))
