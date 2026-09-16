"""Record the version of indexed video chunks.

Revision ID: 20260916video
Revises: 4d8cbb192658
"""

from alembic import op
import sqlalchemy as sa

revision = "20260916video"
down_revision = "4d8cbb192658"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("media", sa.Column("video_version", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("media", "video_version")
