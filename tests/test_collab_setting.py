"""In-person / online collaboration setting (chat.collab_setting)."""

import pytest

from src.main import app as flask_app
from src.app import db
from src.models import User, Room, Chat, RoomMember


@pytest.fixture
def client():
    with flask_app.app_context():
        flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, RATELIMIT_ENABLED=False)
        db.drop_all()
        # SQLite can't render document_chunk.search_vector (Postgres-only TSVECTOR).
        tables = [t for t in db.metadata.sorted_tables if t.name != "document_chunk"]
        db.metadata.create_all(bind=db.engine, tables=tables)
        yield flask_app.test_client()
        db.session.remove()
        db.drop_all()


def _setup():
    owner = User(username="owner", email="owner@example.edu", display_name="Owner", password_hash="x")
    member = User(username="member", email="member@example.edu", display_name="Member", password_hash="x")
    outsider = User(username="outsider", email="out@example.edu", display_name="Out", password_hash="x")
    db.session.add_all([owner, member, outsider])
    db.session.commit()
    room = Room(name="Room", owner_id=owner.id)
    db.session.add(room)
    db.session.commit()
    db.session.add(RoomMember(room_id=room.id, user_id=member.id))
    chat = Chat(title="Chat", room_id=room.id, created_by=owner.id)
    db.session.add(chat)
    db.session.commit()
    return owner.id, member.id, outsider.id, chat.id


def _login(client, user_id):
    with client.session_transaction() as s:
        s["user_id"] = user_id


def test_new_chat_defaults_to_off(client):
    _, member_id, _, chat_id = _setup()
    _login(client, member_id)
    resp = client.get(f"/chat/{chat_id}/collab-setting")
    assert resp.status_code == 200
    assert resp.get_json()["collab_setting"] == "off"


def test_member_change_is_shared_with_the_group(client):
    owner_id, member_id, _, chat_id = _setup()
    _login(client, member_id)
    resp = client.post(f"/chat/{chat_id}/collab-setting", json={"collab_setting": "in_person"})
    assert resp.status_code == 200 and resp.get_json()["collab_setting"] == "in_person"

    # The owner (another person in the same chat) sees the same setting.
    _login(client, owner_id)
    assert client.get(f"/chat/{chat_id}/collab-setting").get_json()["collab_setting"] == "in_person"
    assert db.session.get(Chat, chat_id).collab_setting == "in_person"


def test_invalid_value_is_rejected(client):
    _, member_id, _, chat_id = _setup()
    _login(client, member_id)
    resp = client.post(f"/chat/{chat_id}/collab-setting", json={"collab_setting": "on_mars"})
    assert resp.status_code == 400
    assert db.session.get(Chat, chat_id).collab_setting_value == "off"


def test_non_member_cannot_change_it(client):
    _, _, outsider_id, chat_id = _setup()
    _login(client, outsider_id)
    client.post(f"/chat/{chat_id}/collab-setting", json={"collab_setting": "online"})
    assert db.session.get(Chat, chat_id).collab_setting_value == "off"


# --- AI prompt: the setting changes the system prompt -------------------------

def _system_prompt_for(chat_id):
    from src.utils.openai_utils import _prepare_anthropic_completion
    chat = db.session.get(Chat, chat_id)
    _messages, system_prompt, _max_tokens, _opts = _prepare_anthropic_completion(chat)
    return system_prompt


def _add_message(chat_id, user_id, text):
    from src.models import Message
    db.session.add(Message(chat_id=chat_id, user_id=user_id, role="user", content=text))
    db.session.commit()


def test_off_adds_no_group_setting_instruction(client):
    owner_id, _, _, chat_id = _setup()
    _add_message(chat_id, owner_id, "What is photosynthesis?")
    assert "GROUP SETTING" not in _system_prompt_for(chat_id)


def test_in_person_instruction_is_added(client):
    owner_id, _, _, chat_id = _setup()
    _add_message(chat_id, owner_id, "What is photosynthesis?")
    db.session.get(Chat, chat_id).collab_setting = "in_person"
    db.session.commit()
    prompt = _system_prompt_for(chat_id)
    assert "GROUP SETTING: IN PERSON" in prompt
    assert "GROUP SETTING: ONLINE" not in prompt


def test_online_instruction_is_added(client):
    owner_id, _, _, chat_id = _setup()
    _add_message(chat_id, owner_id, "What is photosynthesis?")
    db.session.get(Chat, chat_id).collab_setting = "online"
    db.session.commit()
    prompt = _system_prompt_for(chat_id)
    assert "GROUP SETTING: ONLINE" in prompt
    assert "GROUP SETTING: IN PERSON" not in prompt
