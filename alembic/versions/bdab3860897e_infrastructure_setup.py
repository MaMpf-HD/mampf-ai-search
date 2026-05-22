"""infrastructure_setup

Revision ID: bdab3860897e
Revises: 
Create Date: 2026-05-22 12:23:16.524299

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel
import pgvector.sqlalchemy


# revision identifiers, used by Alembic.
revision: str = 'bdab3860897e'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    
    op.execute("""
    CREATE OR REPLACE FUNCTION make_tsvector(lang varchar, txt varchar)
    RETURNS tsvector
    IMMUTABLE
    LANGUAGE plpgsql
    AS $$
    BEGIN
        RETURN to_tsvector(lang::regconfig, txt);
    EXCEPTION WHEN OTHERS THEN
        RETURN to_tsvector('simple'::regconfig, txt);
    END;
    $$;
    """)

def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS make_tsvector(varchar, varchar);")
