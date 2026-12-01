from unittest.mock import Mock

import pytest
from sqlalchemy import event

from caliboo_api import db
from caliboo_api.data.ojt_history import append_message, messages_for, thread_for
from caliboo_api.extension_models import OjtMessage
from caliboo_api.models import User
from caliboo_api.routers import ojt
from caliboo_api.schemas.common import ChatMessage
from caliboo_api.schemas.ojt import OjtChatRequest


@pytest.mark.parametrize("count", [0, 5, 15])
def test_chat_loads_only_the_latest_messages_from_its_thread(user_ids, monkeypatch, count):
    reply = Mock(return_value=ChatMessage(id="reply", role="bot", text="返信"))
    monkeypatch.setattr(ojt, "build_grounded_reply", reply)
    with db.session_scope() as session:
        user = session.get(User, user_ids["yuki"])
        thread = thread_for(session, user.id, "dev")
        other_department = thread_for(session, user.id, "qa")
        other_user = thread_for(session, user_ids["sora"], "dev")
        expected = []
        for number in range(count):
            role = "me" if number % 2 == 0 else "bot"
            expected.append(append_message(session, thread, role, str(number)))
            append_message(session, other_department, "me", "別部署")
            append_message(session, other_user, "me", "別ユーザー")
        session.commit()
        assert messages_for(session, thread) == expected

        loaded = []

        @event.listens_for(session, "loaded_as_persistent")
        def record_message_load(_session, row):
            if isinstance(row, OjtMessage):
                loaded.append(row.id)

        ojt.post_chat(OjtChatRequest(deptId="dev", text="次の質問"), user, session)

    assert reply.call_args.args[-1] == expected[-12:]
    assert len(loaded) == min(count, 12)
