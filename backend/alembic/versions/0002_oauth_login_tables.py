"""oauth_login_tables

Revision ID: a91d4f2c7e10
Revises: 82acbd73b0b9
Create Date: 2026-12-07 20:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a91d4f2c7e10"
down_revision: Union[str, None] = "82acbd73b0b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("auth_provider", sa.String(length=32), server_default="email", nullable=False)
        )
        batch_op.add_column(sa.Column("avatar_url", sa.String(length=1024), nullable=True))

    op.create_table(
        "user_identities",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_user_id", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("avatar_url", sa.String(length=1024), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_user_id", name="uq_user_identity_provider_uid"),
    )
    with op.batch_alter_table("user_identities", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_user_identities_provider"), ["provider"], unique=False)
        batch_op.create_index(batch_op.f("ix_user_identities_user_id"), ["user_id"], unique=False)

    op.create_table(
        "auth_oauth_states",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("state_token", sa.String(length=128), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("code_verifier", sa.String(length=128), nullable=False),
        sa.Column("redirect_uri", sa.String(length=512), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("auth_oauth_states", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_auth_oauth_states_state_token"), ["state_token"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("auth_oauth_states", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_auth_oauth_states_state_token"))
    op.drop_table("auth_oauth_states")

    with op.batch_alter_table("user_identities", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_identities_user_id"))
        batch_op.drop_index(batch_op.f("ix_user_identities_provider"))
    op.drop_table("user_identities")

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("avatar_url")
        batch_op.drop_column("auth_provider")
