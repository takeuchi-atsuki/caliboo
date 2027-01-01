"""課題案・配信先・部署設定・強み解釈の追加。"""

from alembic import op
import sqlalchemy as sa

revision = "0002_features"
down_revision = '0001_core'


def upgrade() -> None:
    op.create_table(
        'assignment_proposals',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('target_user_id', sa.BigInteger(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('body', sa.String(), nullable=False),
        sa.Column('message_for_member', sa.String(), nullable=True),
        sa.Column('aim', sa.String(), nullable=False),
        sa.Column('rationale', sa.String(), nullable=False),
        sa.Column('estimate_minutes', sa.Integer(), nullable=False),
        sa.Column('materials', sa.JSON(), nullable=False),
        sa.Column('progress', sa.JSON(), nullable=False),
        sa.Column('theme_key', sa.String(), nullable=False),
        sa.Column('generator', sa.String(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.Column('assignment_id', sa.BigInteger(), nullable=True),
        sa.Column('reject_reason', sa.String(), nullable=True),
        sa.Column('decided_by', sa.BigInteger(), nullable=True),
        sa.Column('decided_at', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['assignment_id'], ['assignments.id']),
        sa.ForeignKeyConstraint(['decided_by'], ['users.id']),
        sa.ForeignKeyConstraint(['target_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(
        'uq_assignment_proposals_pending', 'assignment_proposals', ['target_user_id'],
        unique=True, postgresql_where=sa.text('assignment_id IS NULL AND decided_at IS NULL'),
    )
    op.create_table(
        'assignment_recipients',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('assignment_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('message_for_member', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['assignment_id'], ['assignments.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('assignment_id')
    )
    op.create_table(
        'ojt_configurations',
        sa.Column('department_id', sa.String(), nullable=False),
        sa.Column('quick_asks', sa.JSON(), nullable=False),
        sa.Column('reply_guidance', sa.String(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id']),
        sa.PrimaryKeyConstraint('department_id')
    )
    op.create_table(
        'proposal_revisions',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('proposal_id', sa.BigInteger(), nullable=False),
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('instruction', sa.String(), nullable=False),
        sa.Column('previous', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['job_id'], ['agent_jobs.id']),
        sa.ForeignKeyConstraint(['proposal_id'], ['assignment_proposals.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('job_id')
    )
    op.create_table(
        'strength_interpretations',
        sa.Column('candidate_id', sa.BigInteger(), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('summary', sa.String(), nullable=False),
        sa.Column('scope_note', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['candidate_id'], ['strength_candidates.id']),
        sa.PrimaryKeyConstraint('candidate_id')
    )


def downgrade() -> None:
    op.drop_table('strength_interpretations')
    op.drop_table('proposal_revisions')
    op.drop_table('ojt_configurations')
    op.drop_table('assignment_recipients')
    op.drop_index('uq_assignment_proposals_pending', table_name='assignment_proposals')
    op.drop_table('assignment_proposals')
