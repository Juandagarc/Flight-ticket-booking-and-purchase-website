"""La promoción aplica a una clase (HU-022).

El documento de historias de usuario fija que cada promoción aplica a una clase, pero la tabla
del modelo E-R no tenía esa columna.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE promocion ADD COLUMN clase VARCHAR(9) NOT NULL DEFAULT 'ECONOMICA'")
    op.execute("ALTER TABLE promocion ALTER COLUMN clase DROP DEFAULT")
    op.execute(
        "ALTER TABLE promocion ADD CONSTRAINT ck_promocion_4 CHECK (clase IN ('PRIMERA', 'ECONOMICA'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE promocion DROP CONSTRAINT ck_promocion_4")
    op.execute("ALTER TABLE promocion DROP COLUMN clase")
