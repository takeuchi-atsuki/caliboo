from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session

from caliboo_api.auth.deps import get_current_user
from caliboo_api.data.report_data import (
    create_report,
    delete_draft,
    fetch_draft_list,
    fetch_report_history,
    fetch_report_history_detail,
    fetch_report_history_page,
)
from caliboo_api.db import get_session
from caliboo_api.data.agent_jobs import enqueue_strength
from caliboo_api.data.proposal_extensions import auto_propose
from caliboo_api.models import User
from caliboo_api.schemas.report import (
    ReportDraftListResponse,
    ReportHistoryItem,
    ReportHistoryPage,
    ReportHistoryResponse,
    ReportRequest,
    ReportResponse,
)

router = APIRouter(prefix="/api/report", tags=["report"])


@router.post("", response_model=ReportResponse)
def submit_report(
    payload: ReportRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> ReportResponse:
    report = create_report(session, user.id, payload)
    if report.status == "submitted" and user.role == "member":
        enqueue_strength(session, user.id)
        auto_propose(session, user.id)
    report_id = f"rpt_{payload.date.replace('-', '')}_{report.id}"
    return ReportResponse(
        id=report_id,
        status=report.status,
        savedAt=report.saved_at,
    )


@router.get("/history", response_model=ReportHistoryResponse)
def get_report_history(user: User = Depends(get_current_user)) -> ReportHistoryResponse:
    return ReportHistoryResponse(history=fetch_report_history(user.id))


@router.get("/history/page", response_model=ReportHistoryPage)
def get_report_history_page(
    before_id: int | None = Query(default=None, alias="beforeId", ge=1, le=2**63 - 1),
    user: User = Depends(get_current_user),
) -> ReportHistoryPage:
    page = fetch_report_history_page(user.id, before_id)
    if page is None:
        raise HTTPException(status_code=404, detail="report not found")
    return page


@router.get("/history/{report_id}", response_model=ReportHistoryItem)
def get_report_history_detail(
    report_id: int = Path(ge=1, le=2**63 - 1),
    user: User = Depends(get_current_user),
) -> ReportHistoryItem:
    report = fetch_report_history_detail(user.id, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="report not found")
    return report


@router.get("/drafts", response_model=ReportDraftListResponse)
def get_report_drafts(user: User = Depends(get_current_user)) -> ReportDraftListResponse:
    return ReportDraftListResponse(drafts=fetch_draft_list(user.id))


@router.delete("/drafts/{report_id}", status_code=204)
def delete_report_draft(
    report_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Response:
    deleted = delete_draft(session, user.id, report_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"draft not found: {report_id}")
    return Response(status_code=204)
