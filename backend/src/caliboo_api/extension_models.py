"""既存DBを破壊せず追加する運用テーブル。"""

from sqlalchemy import JSON, BigInteger, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from caliboo_api.models import Base


class AccountState(Base):
    __tablename__ = "account_states"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    active: Mapped[bool] = mapped_column(default=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"))


class DepartmentHistory(Base):
    __tablename__ = "department_history"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"))
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[str] = mapped_column()


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source: Mapped[str] = mapped_column(index=True)
    attempted_at: Mapped[int] = mapped_column(BigInteger)


class PasswordReset(Base):
    """管理者が発行した一度限りの再設定コード。平文は保存しない。"""

    __tablename__ = "password_resets"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    token_hash: Mapped[str] = mapped_column()
    expires_at: Mapped[int] = mapped_column(BigInteger)


class PasswordResetAttempt(Base):
    """接続元別の再設定失敗履歴。"""

    __tablename__ = "password_reset_attempts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source: Mapped[str] = mapped_column(index=True)
    attempted_at: Mapped[int] = mapped_column(BigInteger)


class UserProgress(Base):
    __tablename__ = "user_progress_categories"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    category_id: Mapped[str] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column()
    percent: Mapped[int] = mapped_column()


class QuizSuccess(Base):
    __tablename__ = "quiz_successes"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("quiz_questions.id"), primary_key=True)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("quiz_questions.id"))
    selected_index: Mapped[int] = mapped_column()
    correct: Mapped[bool] = mapped_column()
    answered_at: Mapped[int] = mapped_column(BigInteger)


class QuizReview(Base):
    __tablename__ = "quiz_reviews"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("quiz_questions.id"), primary_key=True)
    attempts: Mapped[int] = mapped_column()
    correct_streak: Mapped[int] = mapped_column()
    last_correct: Mapped[bool] = mapped_column()
    last_answered_at: Mapped[int] = mapped_column(BigInteger)
    due_at: Mapped[int] = mapped_column(BigInteger)


class OjtConfiguration(Base):
    __tablename__ = "ojt_configurations"
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"), primary_key=True)
    quick_asks: Mapped[list] = mapped_column(JSON)
    reply_guidance: Mapped[str] = mapped_column(default="")
    revision: Mapped[int] = mapped_column(default=1)


class OjtThread(Base):
    __tablename__ = "ojt_threads"
    __table_args__ = (UniqueConstraint("user_id", "department_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"))
    escalated_at: Mapped[str | None] = mapped_column()
    resolved_at: Mapped[str | None] = mapped_column()


class OjtMessage(Base):
    __tablename__ = "ojt_messages"
    __table_args__ = (Index("ix_ojt_messages_thread_id_id", "thread_id", "id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("ojt_threads.id"))
    role: Mapped[str] = mapped_column()
    text: Mapped[str] = mapped_column()
    references: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[str] = mapped_column()


class AgentJob(Base):
    __tablename__ = "agent_jobs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column()
    fingerprint: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(default="pending")
    materials: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column()
    completed_at: Mapped[str | None] = mapped_column()


class StrengthCandidate(Base):
    __tablename__ = "strength_candidates"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    job_id: Mapped[int] = mapped_column(ForeignKey("agent_jobs.id"))
    label: Mapped[str] = mapped_column()
    skill_code: Mapped[str] = mapped_column()
    confidence: Mapped[int] = mapped_column()
    evidence: Mapped[list] = mapped_column(JSON)
    growth_action: Mapped[str] = mapped_column()
    status: Mapped[str] = mapped_column(default="pending")
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[str | None] = mapped_column()


class AgentJobContext(Base):
    __tablename__ = "agent_job_contexts"
    job_id: Mapped[int] = mapped_column(ForeignKey("agent_jobs.id"), primary_key=True)
    context: Mapped[dict] = mapped_column(JSON)


class AgentJobExecution(Base):
    __tablename__ = "agent_job_executions"
    job_id: Mapped[int] = mapped_column(ForeignKey("agent_jobs.id"), primary_key=True)
    attempts: Mapped[int] = mapped_column(default=0)
    lease_token: Mapped[str | None] = mapped_column()
    leased_until: Mapped[int] = mapped_column(BigInteger, default=0)
    next_attempt_at: Mapped[int] = mapped_column(BigInteger, default=0)
    last_error: Mapped[str | None] = mapped_column()


class StrengthCheckpoint(Base):
    """ジョブの資料とモデル・区間が一致する、検証済みの途中結果。"""

    __tablename__ = "strength_checkpoints"
    job_id: Mapped[int] = mapped_column(ForeignKey("agent_jobs.id"), primary_key=True)
    model_digest: Mapped[str] = mapped_column(primary_key=True)
    step_key: Mapped[str] = mapped_column(primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)


class StrengthInterpretation(Base):
    """旧候補テーブルを変更せず、能力・仕事の進め方の解釈を保持する。"""

    __tablename__ = "strength_interpretations"
    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("strength_candidates.id"), primary_key=True,
    )
    kind: Mapped[str] = mapped_column()
    summary: Mapped[str] = mapped_column(default="")
    scope_note: Mapped[str] = mapped_column(default="")


class StrengthEvaluation(Base):
    __tablename__ = "strength_evaluations"
    __table_args__ = (UniqueConstraint("job_id", "reviewer_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("agent_jobs.id"))
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    match: Mapped[str] = mapped_column()
    accepted: Mapped[bool] = mapped_column()
    comment: Mapped[str] = mapped_column()


class StrengthHoldoutCase(Base):
    __tablename__ = "strength_holdout_cases"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), unique=True)
    materials: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column()
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[str] = mapped_column()
    status: Mapped[str] = mapped_column(default="labeling")
    result: Mapped[dict | None] = mapped_column(JSON)
    result_at: Mapped[str | None] = mapped_column()
    result_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class StrengthHoldoutLabel(Base):
    __tablename__ = "strength_holdout_labels"
    case_id: Mapped[int] = mapped_column(ForeignKey("strength_holdout_cases.id"), primary_key=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    skill_codes: Mapped[list] = mapped_column(JSON)
    comment: Mapped[str] = mapped_column()
    labeled_at: Mapped[str] = mapped_column()
    accepted: Mapped[bool | None] = mapped_column()
    acceptance_comment: Mapped[str | None] = mapped_column()
    accepted_at: Mapped[str | None] = mapped_column()


class SubmissionScore(Base):
    __tablename__ = "submission_scores"
    submission_id: Mapped[int] = mapped_column(
        ForeignKey("assignment_submissions.id"), primary_key=True,
    )
    score: Mapped[int | None] = mapped_column()


class ProposalRevision(Base):
    __tablename__ = "proposal_revisions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("assignment_proposals.id"))
    job_id: Mapped[int] = mapped_column(ForeignKey("agent_jobs.id"), unique=True)
    instruction: Mapped[str] = mapped_column()
    previous: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column()


class ProposalAutomation(Base):
    __tablename__ = "proposal_automation"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    last_date: Mapped[str] = mapped_column()


class LearningAction(Base):
    __tablename__ = "learning_actions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    candidate_id: Mapped[int | None] = mapped_column(ForeignKey("strength_candidates.id"))
    strength_snapshot: Mapped[dict | None] = mapped_column(JSON)
    title: Mapped[str] = mapped_column()
    success_criteria: Mapped[str] = mapped_column()
    due_date: Mapped[str | None] = mapped_column()
    status: Mapped[str] = mapped_column(default="planned")
    reflection: Mapped[str] = mapped_column(default="")
    revision: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[str] = mapped_column()
    updated_at: Mapped[str] = mapped_column()
