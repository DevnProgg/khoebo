"""services and mixed sale items

Revision ID: ef462b956a7f
Revises: 20ac806b791a
Create Date: 2026-11-25 21:55:27.533160

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = 'ef462b956a7f'
down_revision: str | None = '20ac806b791a'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('services',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('business_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('unit_price', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], name=op.f('fk_services_business_id_businesses'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_services'))
    )
    with op.batch_alter_table('services', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_services_business_id'), ['business_id'], unique=False)

    with op.batch_alter_table('sale_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('service_id', sa.Uuid(), nullable=True))
        batch_op.alter_column('product_id', existing_type=sa.Uuid(), nullable=True)
        batch_op.create_index(batch_op.f('ix_sale_items_service_id'), ['service_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_sale_items_service_id_services'), 'services', ['service_id'], ['id'], ondelete='RESTRICT')


def downgrade() -> None:
    with op.batch_alter_table('sale_items', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_sale_items_service_id_services'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_sale_items_service_id'))
        batch_op.alter_column('product_id', existing_type=sa.Uuid(), nullable=False)
        batch_op.drop_column('service_id')

    with op.batch_alter_table('services', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_services_business_id'))

    op.drop_table('services')
