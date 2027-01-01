"""PostgreSQLの基本テーブル。"""

from alembic import op
import sqlalchemy as sa

revision = "0001_core"
down_revision = None


def upgrade() -> None:
    op.create_table(
        'assignments',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('body', sa.String(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'certifications',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('achievement_percent', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'departments',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('icon', sa.String(), nullable=False),
        sa.Column('color', sa.String(), nullable=False),
        sa.Column('knowledge_count', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'login_attempts',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('source', sa.String(), nullable=False),
        sa.Column('attempted_at', sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_login_attempts_source'), 'login_attempts', ['source'])
    op.create_table(
        'password_reset_attempts',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('source', sa.String(), nullable=False),
        sa.Column('attempted_at', sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(
        op.f('ix_password_reset_attempts_source'), 'password_reset_attempts', ['source'],
    )
    op.create_table(
        'poc_runs',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('persona_key', sa.String(), nullable=False),
        sa.Column('subject_id', sa.String(), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('injected_persona', sa.String(), nullable=True),
        sa.Column('trajectory', sa.JSON(), nullable=False),
        sa.Column('diary', sa.JSON(), nullable=False),
        sa.Column('reviews', sa.JSON(), nullable=False),
        sa.Column('strengths', sa.JSON(), nullable=False),
        sa.Column('trace', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'progress_categories',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('percent', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'quiz_questions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('category', sa.String(), nullable=False),
        sa.Column('text', sa.String(), nullable=False),
        sa.Column('choices', sa.JSON(), nullable=False),
        sa.Column('correct_index', sa.Integer(), nullable=False),
        sa.Column('explanation', sa.String(), nullable=False),
        sa.Column('time_limit_sec', sa.Integer(), nullable=False),
        sa.Column('source', sa.String(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'related_questions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('question_count', sa.Integer(), nullable=False),
        sa.Column('tags', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'users',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('login_id', sa.String(), nullable=False),
        sa.Column('display_name', sa.String(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('password_hash', sa.String(), nullable=True),
        sa.Column('external_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('external_id'),
        sa.UniqueConstraint('login_id')
    )
    op.create_table(
        'account_states',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('department_id', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table(
        'agent_jobs',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('fingerprint', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('materials', sa.JSON(), nullable=False),
        sa.Column('result', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.Column('completed_at', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('fingerprint')
    )
    op.create_table(
        'assignment_submissions',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('assignment_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('answer_text', sa.String(), nullable=False),
        sa.Column('submitted_at', sa.String(), nullable=False),
        sa.Column('feedback_comment', sa.String(), nullable=True),
        sa.Column('feedback_at', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['assignment_id'], ['assignments.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'assignment_id', 'user_id', name='uq_assignment_submissions_assignment_user',
        )
    )
    op.create_table(
        'department_history',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('department_id', sa.String(), nullable=True),
        sa.Column('changed_by', sa.BigInteger(), nullable=False),
        sa.Column('changed_at', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['changed_by'], ['users.id']),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'department_messages',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('department_id', sa.String(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('text', sa.String(), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'home_profile',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('user_streak_days', sa.Integer(), nullable=False),
        sa.Column('strength1_label', sa.String(), nullable=False),
        sa.Column('strength1_tone', sa.String(), nullable=False),
        sa.Column('strength2_label', sa.String(), nullable=False),
        sa.Column('strength2_tone', sa.String(), nullable=False),
        sa.Column('strength3_label', sa.String(), nullable=False),
        sa.Column('strength3_tone', sa.String(), nullable=False),
        sa.Column('certification_id', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['certification_id'], ['certifications.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('certification_id'),
        sa.UniqueConstraint('user_id')
    )
    op.create_table(
        'knowledge_items',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('department_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('description', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'ojt_threads',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('department_id', sa.String(), nullable=False),
        sa.Column('escalated_at', sa.String(), nullable=True),
        sa.Column('resolved_at', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'department_id')
    )
    op.create_table(
        'password_resets',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('token_hash', sa.String(), nullable=False),
        sa.Column('expires_at', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table(
        'proposal_automation',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('last_date', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table(
        'quiz_attempts',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('question_id', sa.String(), nullable=False),
        sa.Column('selected_index', sa.Integer(), nullable=False),
        sa.Column('correct', sa.Boolean(), nullable=False),
        sa.Column('answered_at', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['quiz_questions.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_quiz_attempts_user_id'), 'quiz_attempts', ['user_id'])
    op.create_table(
        'quiz_reviews',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('question_id', sa.String(), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('correct_streak', sa.Integer(), nullable=False),
        sa.Column('last_correct', sa.Boolean(), nullable=False),
        sa.Column('last_answered_at', sa.BigInteger(), nullable=False),
        sa.Column('due_at', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['quiz_questions.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('user_id', 'question_id')
    )
    op.create_table(
        'quiz_successes',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('question_id', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['quiz_questions.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('user_id', 'question_id')
    )
    op.create_table(
        'reports',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('date', sa.String(), nullable=False),
        sa.Column('keep', sa.String(), nullable=False),
        sa.Column('problem', sa.String(), nullable=False),
        sa.Column('try', sa.String(), nullable=False),
        sa.Column('mood', sa.JSON(), nullable=True),
        sa.Column('mood_comment', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('saved_at', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'user_progress_categories',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('category_id', sa.String(), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('percent', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('user_id', 'category_id')
    )
    op.create_table(
        'user_sessions',
        sa.Column('token_hash', sa.String(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.Column('expires_at', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('token_hash')
    )
    op.create_table(
        'agent_job_contexts',
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('context', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['job_id'], ['agent_jobs.id']),
        sa.PrimaryKeyConstraint('job_id')
    )
    op.create_table(
        'agent_job_executions',
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('lease_token', sa.String(), nullable=True),
        sa.Column('leased_until', sa.BigInteger(), nullable=False),
        sa.Column('next_attempt_at', sa.BigInteger(), nullable=False),
        sa.Column('last_error', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['job_id'], ['agent_jobs.id']),
        sa.PrimaryKeyConstraint('job_id')
    )
    op.create_table(
        'ojt_messages',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('thread_id', sa.BigInteger(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('text', sa.String(), nullable=False),
        sa.Column('references', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['thread_id'], ['ojt_threads.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'strength_candidates',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('skill_code', sa.String(), nullable=False),
        sa.Column('confidence', sa.Integer(), nullable=False),
        sa.Column('evidence', sa.JSON(), nullable=False),
        sa.Column('growth_action', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('decided_by', sa.BigInteger(), nullable=True),
        sa.Column('decided_at', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['decided_by'], ['users.id']),
        sa.ForeignKeyConstraint(['job_id'], ['agent_jobs.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'strength_checkpoints',
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('model_digest', sa.String(), nullable=False),
        sa.Column('step_key', sa.String(), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['job_id'], ['agent_jobs.id']),
        sa.PrimaryKeyConstraint('job_id', 'model_digest', 'step_key')
    )
    op.create_table(
        'strength_evaluations',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('job_id', sa.BigInteger(), nullable=False),
        sa.Column('reviewer_id', sa.BigInteger(), nullable=False),
        sa.Column('match', sa.String(), nullable=False),
        sa.Column('accepted', sa.Boolean(), nullable=False),
        sa.Column('comment', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['job_id'], ['agent_jobs.id']),
        sa.ForeignKeyConstraint(['reviewer_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('job_id', 'reviewer_id')
    )
    op.create_table(
        'strength_holdout_cases',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('report_id', sa.BigInteger(), nullable=False),
        sa.Column('materials', sa.JSON(), nullable=False),
        sa.Column('digest', sa.String(), nullable=False),
        sa.Column('created_by', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('result', sa.JSON(), nullable=True),
        sa.Column('result_at', sa.String(), nullable=True),
        sa.Column('result_by', sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.ForeignKeyConstraint(['report_id'], ['reports.id']),
        sa.ForeignKeyConstraint(['result_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('report_id')
    )
    op.create_table(
        'submission_scores',
        sa.Column('submission_id', sa.BigInteger(), nullable=False),
        sa.Column('score', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['submission_id'], ['assignment_submissions.id']),
        sa.PrimaryKeyConstraint('submission_id')
    )
    op.create_table(
        'learning_actions',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('candidate_id', sa.BigInteger(), nullable=True),
        sa.Column('strength_snapshot', sa.JSON(), nullable=True),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('success_criteria', sa.String(), nullable=False),
        sa.Column('due_date', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('reflection', sa.String(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.String(), nullable=False),
        sa.Column('updated_at', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['candidate_id'], ['strength_candidates.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_learning_actions_user_id'), 'learning_actions', ['user_id'])
    op.create_table(
        'strength_holdout_labels',
        sa.Column('case_id', sa.BigInteger(), nullable=False),
        sa.Column('reviewer_id', sa.BigInteger(), nullable=False),
        sa.Column('skill_codes', sa.JSON(), nullable=False),
        sa.Column('comment', sa.String(), nullable=False),
        sa.Column('labeled_at', sa.String(), nullable=False),
        sa.Column('accepted', sa.Boolean(), nullable=True),
        sa.Column('acceptance_comment', sa.String(), nullable=True),
        sa.Column('accepted_at', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['case_id'], ['strength_holdout_cases.id']),
        sa.ForeignKeyConstraint(['reviewer_id'], ['users.id']),
        sa.PrimaryKeyConstraint('case_id', 'reviewer_id')
    )


def downgrade() -> None:
    op.drop_table('strength_holdout_labels')
    op.drop_index(op.f('ix_learning_actions_user_id'), table_name='learning_actions')
    op.drop_table('learning_actions')
    op.drop_table('submission_scores')
    op.drop_table('strength_holdout_cases')
    op.drop_table('strength_evaluations')
    op.drop_table('strength_checkpoints')
    op.drop_table('strength_candidates')
    op.drop_table('ojt_messages')
    op.drop_table('agent_job_executions')
    op.drop_table('agent_job_contexts')
    op.drop_table('user_sessions')
    op.drop_table('user_progress_categories')
    op.drop_table('reports')
    op.drop_table('quiz_successes')
    op.drop_table('quiz_reviews')
    op.drop_index(op.f('ix_quiz_attempts_user_id'), table_name='quiz_attempts')
    op.drop_table('quiz_attempts')
    op.drop_table('proposal_automation')
    op.drop_table('password_resets')
    op.drop_table('ojt_threads')
    op.drop_table('knowledge_items')
    op.drop_table('home_profile')
    op.drop_table('department_messages')
    op.drop_table('department_history')
    op.drop_table('assignment_submissions')
    op.drop_table('agent_jobs')
    op.drop_table('account_states')
    op.drop_table('users')
    op.drop_table('related_questions')
    op.drop_table('quiz_questions')
    op.drop_table('progress_categories')
    op.drop_table('poc_runs')
    op.drop_index(op.f('ix_password_reset_attempts_source'), table_name='password_reset_attempts')
    op.drop_table('password_reset_attempts')
    op.drop_index(op.f('ix_login_attempts_source'), table_name='login_attempts')
    op.drop_table('login_attempts')
    op.drop_table('departments')
    op.drop_table('certifications')
    op.drop_table('assignments')
