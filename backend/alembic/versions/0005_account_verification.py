# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Self-service password reset, email verification and last-login tracking.

Additive — no data loss on upgrade.

Existing accounts are backfilled as is_verified = false. That is deliberate and
not a downgrade of their access: verification is not a login gate, so nobody is
locked out; the flag simply reports, honestly, that we have not yet confirmed we
can reach those addresses. Marking pre-existing rows "verified" would assert
something never actually checked.

Create Date: 2026-08-02
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "verification_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        # Recipient: whoever must type the code.
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Subject of the action, when it is not the recipient (an admin
        # confirming the deactivation of somebody else's account).
        sa.Column(
            "target_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "purpose",
            sa.Enum(
                "password_reset",
                "email_verification",
                "user_deactivation",
                name="code_purpose",
            ),
            nullable=False,
        ),
        # The bcrypt hash of the code, never the code itself.
        sa.Column("code_hash", sa.String(255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_verification_codes_user_purpose", "verification_codes", ["user_id", "purpose"]
    )


def downgrade() -> None:
    op.drop_index("ix_verification_codes_user_purpose", table_name="verification_codes")
    op.drop_table("verification_codes")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "is_verified")
    # The enum type is created implicitly by the table on PostgreSQL; drop it so
    # a re-upgrade does not collide with a leftover type.
    sa.Enum(name="code_purpose").drop(op.get_bind(), checkfirst=True)
