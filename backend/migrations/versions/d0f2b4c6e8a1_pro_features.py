"""Pro features: WhatsApp messages and wallet, cash-order confirmation, invoice numbers, assistant

Revision ID: d0f2b4c6e8a1
Revises: c9e1a3b5d7f0
Create Date: 2026-12-23 08:41:50.422611

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'd0f2b4c6e8a1'
down_revision: Union[str, Sequence[str], None] = 'c9e1a3b5d7f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table('assistant_questions',
    sa.Column('period', sa.String(length=7), nullable=False),
    sa.Column('question', sa.Text(), nullable=False),
    sa.Column('answer', sa.Text(), nullable=True),
    sa.Column('facts', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('asked_by', sa.String(length=255), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("period ~ '^[0-9]{4}-[0-9]{2}$'", name=op.f('ck_assistant_questions_period_valid')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_assistant_questions_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_assistant_questions'))
    )
    op.create_index('ix_assistant_questions_tenant_period', 'assistant_questions', ['tenant_id', 'period'], unique=False)
    op.create_table('whatsapp_campaigns',
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('audience', sa.String(length=20), server_default='ALL', nullable=False),
    sa.Column('status', sa.String(length=10), server_default='DRAFT', nullable=False),
    sa.Column('recipients', sa.Integer(), server_default='0', nullable=False),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_whatsapp_campaigns_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_whatsapp_campaigns'))
    )
    op.create_index('ix_whatsapp_campaigns_tenant_id', 'whatsapp_campaigns', ['tenant_id'], unique=False)
    op.create_table('whatsapp_consents',
    sa.Column('phone', sa.String(length=16), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=True),
    sa.Column('agreed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('source', sa.String(length=20), nullable=True),
    sa.Column('stopped_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_whatsapp_consents_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_whatsapp_consents')),
    sa.UniqueConstraint('tenant_id', 'phone', name='uq_whatsapp_consents_tenant_phone')
    )
    op.create_table('whatsapp_settings',
    sa.Column('order_updates', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('cod_confirmation', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('cart_reminders', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('daily_summary', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('order_updates_since', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cod_confirmation_since', sa.DateTime(timezone=True), nullable=True),
    sa.Column('daily_limit', sa.Integer(), server_default='1000', nullable=False),
    sa.Column('balance', sa.Integer(), server_default='0', nullable=False),
    sa.Column('low_balance', sa.Integer(), server_default='5000', nullable=False),
    sa.Column('low_alert_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('balance >= 0', name=op.f('ck_whatsapp_settings_balance_not_negative')),
    sa.CheckConstraint('daily_limit BETWEEN 1 AND 100000', name=op.f('ck_whatsapp_settings_daily_limit_valid')),
    sa.CheckConstraint('low_balance >= 0', name=op.f('ck_whatsapp_settings_low_balance_valid')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_whatsapp_settings_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_whatsapp_settings')),
    sa.UniqueConstraint('tenant_id', name='uq_whatsapp_settings_tenant_id')
    )
    op.create_table('whatsapp_wallet_entries',
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('amount', sa.Integer(), nullable=False),
    sa.Column('balance_after', sa.Integer(), nullable=False),
    sa.Column('reference', sa.String(length=100), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(kind = 'CHARGE' AND amount < 0) OR (kind IN ('TOPUP', 'REFUND') AND amount > 0)", name=op.f('ck_whatsapp_wallet_entries_amount_matches_kind')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_whatsapp_wallet_entries_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_whatsapp_wallet_entries')),
    sa.UniqueConstraint('reference', name='uq_whatsapp_wallet_entries_reference')
    )
    op.create_index('ix_whatsapp_wallet_entries_tenant', 'whatsapp_wallet_entries', ['tenant_id', 'created_at'], unique=False)
    op.create_table('whatsapp_messages',
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('template', sa.String(length=40), nullable=False),
    sa.Column('to_phone', sa.String(length=16), nullable=False),
    sa.Column('params', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'"), nullable=False),
    sa.Column('link_code', sa.String(length=32), nullable=True),
    sa.Column('link_url', sa.String(length=500), nullable=True),
    sa.Column('dedupe_key', sa.String(length=200), nullable=False),
    sa.Column('order_id', sa.UUID(), nullable=True),
    sa.Column('campaign_id', sa.UUID(), nullable=True),
    sa.Column('status', sa.String(length=10), server_default='PENDING', nullable=False),
    sa.Column('send_after', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('provider_id', sa.String(length=120), nullable=True),
    sa.Column('wa_id', sa.String(length=200), nullable=True),
    sa.Column('reason', sa.String(length=300), nullable=True),
    sa.Column('charge', sa.String(length=10), nullable=True),
    sa.Column('price', sa.Integer(), server_default='0', nullable=False),
    sa.Column('period', sa.String(length=7), nullable=True),
    sa.Column('charged_on', sa.Date(), nullable=True),
    sa.Column('refunded_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("charge IS NULL OR charge IN ('allowance', 'wallet', 'free')", name=op.f('ck_whatsapp_messages_charge_valid')),
    sa.CheckConstraint("kind IN ('order', 'offer', 'platform')", name=op.f('ck_whatsapp_messages_kind_valid')),
    sa.CheckConstraint('price >= 0', name=op.f('ck_whatsapp_messages_price_valid')),
    sa.ForeignKeyConstraint(['campaign_id'], ['whatsapp_campaigns.id'], name='fk_whatsapp_messages_campaign', ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_whatsapp_messages_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_whatsapp_messages')),
    sa.UniqueConstraint('dedupe_key', name='uq_whatsapp_messages_dedupe_key'),
    sa.UniqueConstraint('link_code', name='uq_whatsapp_messages_link_code')
    )
    op.create_index('ix_whatsapp_messages_campaign_id', 'whatsapp_messages', ['campaign_id'], unique=False)
    op.create_index('ix_whatsapp_messages_due', 'whatsapp_messages', ['status', 'send_after'], unique=False)
    op.create_index('ix_whatsapp_messages_provider_id', 'whatsapp_messages', ['provider_id'], unique=False)
    op.create_index('ix_whatsapp_messages_usage', 'whatsapp_messages', ['tenant_id', 'period', 'kind'], unique=False)
    op.create_index('ix_whatsapp_messages_wa_id', 'whatsapp_messages', ['wa_id'], unique=False)
    op.create_table('order_invoices',
    sa.Column('order_id', sa.UUID(), nullable=False),
    sa.Column('financial_year', sa.String(length=4), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('label', sa.String(length=16), nullable=False),
    sa.Column('issued_on', sa.Date(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('tenant_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('number > 0', name=op.f('ck_order_invoices_number_positive')),
    sa.ForeignKeyConstraint(['tenant_id', 'order_id'], ['orders.tenant_id', 'orders.id'], name='fk_order_invoices_order', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_order_invoices_tenant_id_tenants'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_order_invoices')),
    sa.UniqueConstraint('order_id', name='uq_order_invoices_order_id'),
    sa.UniqueConstraint('tenant_id', 'financial_year', 'number', name='uq_order_invoices_number'),
    sa.UniqueConstraint('tenant_id', 'label', name='uq_order_invoices_label')
    )
    op.add_column('gst_settings', sa.Column('invoices_numbered_from', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('cod_confirmation', sa.String(length=15), nullable=True))
    op.add_column('orders', sa.Column('cod_confirmation_at', sa.DateTime(timezone=True), nullable=True))



def downgrade() -> None:
    """Downgrade schema."""

    op.drop_column('orders', 'cod_confirmation_at')
    op.drop_column('orders', 'cod_confirmation')
    op.drop_column('gst_settings', 'invoices_numbered_from')
    op.drop_table('order_invoices')
    op.drop_index('ix_whatsapp_messages_wa_id', table_name='whatsapp_messages')
    op.drop_index('ix_whatsapp_messages_usage', table_name='whatsapp_messages')
    op.drop_index('ix_whatsapp_messages_provider_id', table_name='whatsapp_messages')
    op.drop_index('ix_whatsapp_messages_due', table_name='whatsapp_messages')
    op.drop_index('ix_whatsapp_messages_campaign_id', table_name='whatsapp_messages')
    op.drop_table('whatsapp_messages')
    op.drop_index('ix_whatsapp_wallet_entries_tenant', table_name='whatsapp_wallet_entries')
    op.drop_table('whatsapp_wallet_entries')
    op.drop_table('whatsapp_settings')
    op.drop_table('whatsapp_consents')
    op.drop_index('ix_whatsapp_campaigns_tenant_id', table_name='whatsapp_campaigns')
    op.drop_table('whatsapp_campaigns')
    op.drop_index('ix_assistant_questions_tenant_period', table_name='assistant_questions')
    op.drop_table('assistant_questions')

