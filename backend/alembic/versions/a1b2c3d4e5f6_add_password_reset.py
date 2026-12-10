"""add password reset fields to users

Revision ID: a1b2c3d4e5f6
Revises: 408759dd4205
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa

revision = "a1b2c3d4e5f6"
down_revision = "408759dd4205"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("users", sa.Column("reset_token_ciphertext", sa.String(length=500), nullable=True))
    op.add_column("users", sa.Column("reset_token_expires_at", sa.DateTime(timezone=True), nullable=True))

def downgrade() -> None:
    op.drop_column("users", "reset_token_expires_at")
    op.drop_column("users", "reset_token_ciphertext")
