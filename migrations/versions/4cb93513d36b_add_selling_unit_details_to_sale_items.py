
"""Add selling unit details to sale items

Revision ID: 4cb93513d36b
Revises: 7c860c3d0d1d
Create Date: 2026-12-08 16:27:24.415561

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '4cb93513d36b'
down_revision = '7c860c3d0d1d'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('sale_item', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('product_unit_id', sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column('unit_name', sa.String(length=30), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                'conversion_factor',
                sa.Numeric(precision=12, scale=3),
                nullable=True
            )
        )
        batch_op.add_column(
            sa.Column(
                'base_quantity',
                sa.Numeric(precision=12, scale=3),
                nullable=True
            )
        )

        batch_op.create_foreign_key(
            'fk_sale_item_product_unit_id',
            'product_unit',
            ['product_unit_id'],
            ['id']
        )


def downgrade():
    with op.batch_alter_table('sale_item', schema=None) as batch_op:
        batch_op.drop_constraint(
            'fk_sale_item_product_unit_id',
            type_='foreignkey'
        )

        batch_op.drop_column('base_quantity')
        batch_op.drop_column('conversion_factor')
        batch_op.drop_column('unit_name')
        batch_op.drop_column('product_unit_id')
