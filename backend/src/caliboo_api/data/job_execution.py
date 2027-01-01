"""永続キューの期限付き取得権。推論中はDBトランザクションを保持しない。"""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from caliboo_api.db import session_scope
from caliboo_api.extension_models import (
    AccountState, AgentJob, AgentJobContext, AgentJobExecution, StrengthCheckpoint,
)
from caliboo_api.models import User

MAX_ATTEMPTS = 3
JOB_KINDS = ("strength", "proposal", "proposal_initial")


@dataclass(frozen=True)
class ClaimedJob:
    id: int
    user_id: int
    kind: str
    materials: dict
    context: dict
    token: str


class LostClaim(Exception):
    """別のワーカー、資料の更新、または手動処理により実行権がなくなった。"""


class ModelChanged(Exception):
    """同一試行の途中でローカルモデルの実体が変わった。"""


class StrengthCheckpoints:
    """短いトランザクションで取得権を更新し、同一スナップショットの進捗を保存する。"""

    def __init__(self, claim: ClaimedJob, lease_seconds: int, get_digest: Callable[[], str]):
        self.claim = claim
        self.lease_seconds = lease_seconds
        self.get_digest = get_digest
        self.model_digest: str | None = None

    def _identity(self, key: str) -> tuple[int, str, str]:
        # !NOTE: ネットワーク照会はDBロックの外で行う。実行中にタグが更新された場合も混在させない。
        digest = self.get_digest()
        if self.model_digest is not None and self.model_digest != digest:
            raise ModelChanged()
        self.model_digest = digest
        return self.claim.id, digest, key

    def _renew(self, session: Session) -> None:
        now = int(time.time())
        pending = select(AgentJob.id).join(User, User.id == AgentJob.user_id).outerjoin(
            AccountState, AccountState.user_id == User.id).where(
            AgentJob.id == self.claim.id, AgentJob.status == "pending", User.role == "member",
            or_(AccountState.user_id.is_(None), AccountState.active.is_(True)))
        owned = session.query(AgentJobExecution).filter(
            AgentJobExecution.job_id.in_(pending),
            AgentJobExecution.lease_token == self.claim.token,
            AgentJobExecution.leased_until > now,
        ).update({"leased_until": now + self.lease_seconds}, synchronize_session=False)
        if not owned:
            raise LostClaim()

    def read(self, key: str) -> dict | None:
        identity = self._identity(key)
        with session_scope() as session:
            self._renew(session)
            row = session.get(StrengthCheckpoint, identity)
            payload = row.payload if row is not None else None
            session.commit()
            return payload

    def write(self, key: str, value: dict) -> None:
        job_id, digest, step_key = self._identity(key)
        with session_scope() as session:
            self._renew(session)
            session.execute(insert(StrengthCheckpoint).values(
                job_id=job_id, model_digest=digest, step_key=step_key, payload=value,
            ).on_conflict_do_nothing())
            session.commit()


def claim_next(lease_seconds: int, kinds: tuple[str, ...] = JOB_KINDS) -> ClaimedJob | None:
    now = int(time.time())
    with session_scope() as session:
        # !NOTE: 最終試行中にプロセスが落ちても、永久に「処理中」に残さない。
        exhausted = session.query(AgentJobExecution).join(
            AgentJob, AgentJob.id == AgentJobExecution.job_id).filter(
            AgentJob.status == "pending", AgentJob.kind.in_(kinds),
            AgentJobExecution.attempts >= MAX_ATTEMPTS,
            AgentJobExecution.leased_until <= now).with_for_update(
                of=AgentJobExecution, skip_locked=True).all()
        for execution in exhausted:
            updated = session.query(AgentJob).filter_by(
                id=execution.job_id, status="pending").update({"status": "failed"})
            if updated:
                execution.lease_token = None
                execution.last_error = "lease_expired"
        session.flush()
        available = session.query(AgentJob).join(User, User.id == AgentJob.user_id).outerjoin(
            AccountState, AccountState.user_id == AgentJob.user_id).outerjoin(
            AgentJobExecution, AgentJobExecution.job_id == AgentJob.id).filter(
            AgentJob.status == "pending", AgentJob.kind.in_(kinds), User.role == "member",
            or_(AccountState.user_id.is_(None), AccountState.active.is_(True)),
            or_(AgentJobExecution.job_id.is_(None), and_(
                AgentJobExecution.leased_until <= now, AgentJobExecution.next_attempt_at <= now)),
        ).order_by(AgentJob.id).limit(20).all()
        for job in available:
            session.execute(insert(AgentJobExecution).values(job_id=job.id).
                            on_conflict_do_nothing())
            token = uuid.uuid4().hex
            claimed = session.query(AgentJobExecution).filter(
                AgentJobExecution.job_id == job.id, AgentJobExecution.leased_until <= now,
                AgentJobExecution.next_attempt_at <= now,
                AgentJobExecution.attempts < MAX_ATTEMPTS,
                AgentJobExecution.job_id.in_(select(AgentJob.id).where(
                    AgentJob.status == "pending")),
            ).update(dict(lease_token=token, leased_until=now + lease_seconds,
                          attempts=AgentJobExecution.attempts + 1, last_error=None),
                     synchronize_session=False)
            if claimed:
                context = session.get(AgentJobContext, job.id)
                result = ClaimedJob(job.id, job.user_id, job.kind, job.materials,
                                    context.context if context is not None else {}, token)
                session.commit()
                return result
        session.commit()
        return None


def record_failure(claim: ClaimedJob, code: str, retryable: bool = False,
                   superseded: bool = False) -> None:
    now = int(time.time())
    with session_scope() as session:
        execution = session.get(AgentJobExecution, claim.id)
        if execution is None:
            return
        retry = retryable and execution.attempts < MAX_ATTEMPTS
        updated = session.query(AgentJobExecution).filter(
            AgentJobExecution.job_id == claim.id, AgentJobExecution.lease_token == claim.token,
            AgentJobExecution.leased_until > now,
            AgentJobExecution.job_id.in_(select(AgentJob.id).where(AgentJob.status == "pending")),
        ).update(dict(
            lease_token=None, leased_until=0, last_error=code,
            next_attempt_at=now + (5 if execution.attempts == 1 else 30) if retry else 0,
        ), synchronize_session=False)
        if updated and (not retry or superseded):
            session.query(AgentJob).filter_by(id=claim.id, status="pending").update(
                {"status": "superseded" if superseded else "failed"})
            if superseded and claim.kind == "strength":
                session.query(StrengthCheckpoint).filter_by(job_id=claim.id).delete(
                    synchronize_session=False)
        session.commit()
