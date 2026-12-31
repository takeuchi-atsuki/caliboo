"""OJT画面データのDBアクセス層。"""

from sqlalchemy import case

from caliboo_api.data.seed.ojt_seed import DEPARTMENTS_SEED
from caliboo_api.db import session_scope
from caliboo_api.extension_models import OjtConfiguration
from caliboo_api.models import Department as DepartmentModel
from caliboo_api.models import DepartmentMessage, KnowledgeItem as KnowledgeItemModel
from caliboo_api.schemas.common import ChatMessage
from caliboo_api.schemas.ojt import Department, KnowledgeItem


def fetch_departments() -> list[Department]:
    with session_scope() as session:
        # UPDATE後も旧DBでの画面表示順を維持する。
        order = {item["id"]: i for i, item in enumerate(DEPARTMENTS_SEED)}
        rows = session.query(DepartmentModel).order_by(
            case(order, value=DepartmentModel.id, else_=len(order)), DepartmentModel.id,
        ).all()
        return [
            Department(
                id=row.id,
                name=row.name,
                icon=row.icon,
                color=row.color,
                knowledgeCount=session.query(KnowledgeItemModel).filter_by(
                    department_id=row.id).count(),
                quickAsks=session.get_one(OjtConfiguration, row.id).quick_asks,
            )
            for row in rows
        ]


def get_department(dept_id: str) -> Department | None:
    with session_scope() as session:
        row = session.get(DepartmentModel, dept_id)
        if row is None:
            return None
        return Department(
            id=row.id,
            name=row.name,
            icon=row.icon,
            color=row.color,
            knowledgeCount=session.query(KnowledgeItemModel).filter_by(
                department_id=row.id).count(),
            quickAsks=session.get_one(OjtConfiguration, row.id).quick_asks,
        )


def get_initial_messages(dept_id: str) -> list[ChatMessage] | None:
    with session_scope() as session:
        if session.get(DepartmentModel, dept_id) is None:
            return None

        rows = (
            session.query(DepartmentMessage)
            .filter(DepartmentMessage.department_id == dept_id)
            .order_by(DepartmentMessage.ordinal)
            .all()
        )
        return [
            ChatMessage(id=f"{dept_id}-m{row.ordinal}", role=row.role, text=row.text)
            for row in rows
        ]


def get_knowledge(dept_id: str) -> list[KnowledgeItem] | None:
    with session_scope() as session:
        if session.get(DepartmentModel, dept_id) is None:
            return None

        rows = (
            session.query(KnowledgeItemModel)
            .filter(KnowledgeItemModel.department_id == dept_id)
            .order_by(KnowledgeItemModel.id)
            .all()
        )
        return [
            KnowledgeItem(id=f"k{index}", title=row.title, description=row.description)
            for index, row in enumerate(rows, start=1)
        ]
