"""日報とOJT会話の履歴検索用索引。"""

from alembic import op

revision = "0003_history"
down_revision = '0002_features'


def upgrade() -> None:
    op.create_index('ix_reports_history', 'reports', ['user_id', 'status', 'date', 'id'])
    op.create_index('ix_ojt_messages_thread_id_id', 'ojt_messages', ['thread_id', 'id'])


def downgrade() -> None:
    op.drop_index('ix_ojt_messages_thread_id_id', table_name='ojt_messages')
    op.drop_index('ix_reports_history', table_name='reports')
