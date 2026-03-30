from flask import Flask
from flask_socketio import SocketIO

from web_services.room_store import RoomStore
from web_services.socket_handlers import register_socket_handlers


def _build_server():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "test-secret"
    socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading", logger=False, engineio_logger=False)
    store = RoomStore(secret_key=app.config["SECRET_KEY"])
    register_socket_handlers(socketio, store)
    return app, socketio, store


def _auth_and_create_room(socketio, app):
    client = socketio.test_client(app, flask_test_client=app.test_client())
    issued = client.emit("auth:issue", {}, callback=True)
    assert issued["ok"] is True

    created = client.emit("room:create", {"token": issued["token"]}, callback=True)
    assert created["ok"] is True
    return client, issued, created


def test_game_action_call_is_routed():
    app, socketio, store = _build_server()
    host_client, host_auth, created = _auth_and_create_room(socketio, app)
    room_id = created["room_id"]

    started = host_client.emit("room:start_game", {"token": host_auth["token"], "room_id": room_id}, callback=True)
    assert started["ok"] is True

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.phase = "call_wait"
    room.game.pending_calls = [{"player_id": 0, "calls": {"can_ron": True}}]

    def fake_resolve_pending_call(player_id, action, tiles):
        assert player_id == 0
        assert action == "pass"
        assert tiles == []
        return {"ok": True, "action": "pass"}

    room.game.resolve_pending_call = fake_resolve_pending_call

    ack = host_client.emit(
        "game:action",
        {
            "token": host_auth["token"],
            "room_id": room_id,
            "expected_version": room.version,
            "action": {"type": "call", "call_action": "pass", "tiles": []},
        },
        callback=True,
    )
    assert ack["ok"] is True
    assert ack["action"] == "pass"
    assert ack["result"]["ok"] is True

    host_client.disconnect()


def test_game_action_ankan_and_tsumo_are_routed():
    app, socketio, store = _build_server()
    host_client, host_auth, created = _auth_and_create_room(socketio, app)
    room_id = created["room_id"]

    started = host_client.emit("room:start_game", {"token": host_auth["token"], "room_id": room_id}, callback=True)
    assert started["ok"] is True

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.current_turn = 0
    room.game.phase = "discard"

    def fake_apply_kan(player_id, tile, is_closed=False):
        assert player_id == 0
        assert tile == "1m"
        assert is_closed is True
        return True

    room.game.apply_kan = fake_apply_kan

    ankan_ack = host_client.emit(
        "game:action",
        {
            "token": host_auth["token"],
            "room_id": room_id,
            "expected_version": room.version,
            "action": {"type": "ankan", "tile": "1m"},
        },
        callback=True,
    )
    assert ankan_ack["ok"] is True
    assert ankan_ack["action"] == "ankan"
    assert ankan_ack["result"]["action"] == "ankan"

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.current_turn = 0
    room.game.phase = "discard"
    room.game.check_agari = lambda player_id: player_id == 0
    room.game.check_and_calculate_win = lambda player_id, win_tile, is_tsumo, is_riichi: {
        "agari": True,
        "player_id": player_id,
        "win_tile": win_tile,
    }

    tsumo_ack = host_client.emit(
        "game:action",
        {
            "token": host_auth["token"],
            "room_id": room_id,
            "expected_version": room.version,
            "action": {"type": "tsumo", "win_tile": "2p"},
        },
        callback=True,
    )
    assert tsumo_ack["ok"] is True
    assert tsumo_ack["action"] == "tsumo"
    assert tsumo_ack["result"]["agari"] is True

    host_client.disconnect()


def test_game_action_rejects_unknown_type():
    app, socketio, _store = _build_server()
    host_client, host_auth, created = _auth_and_create_room(socketio, app)

    ack = host_client.emit(
        "game:action",
        {
            "token": host_auth["token"],
            "room_id": created["room_id"],
            "expected_version": created["version"],
            "action": {"type": "unknown"},
        },
        callback=True,
    )
    assert ack["ok"] is False
    assert ack["code"] == "INVALID_ACTION"

    host_client.disconnect()


def test_auth_rejects_invalid_token_on_room_create():
    app, socketio, _store = _build_server()
    client = socketio.test_client(app, flask_test_client=app.test_client())

    ack = client.emit("room:create", {"token": "invalid.token.payload"}, callback=True)

    assert ack["ok"] is False
    assert ack["code"] == "INVALID_TOKEN"
    client.disconnect()


def test_room_create_with_valid_token_preserves_identity():
    app, socketio, _store = _build_server()
    issued_client = socketio.test_client(app, flask_test_client=app.test_client())
    issued = issued_client.emit("auth:issue", {}, callback=True)
    assert issued["ok"] is True
    issued_client.disconnect()

    reconnect_client = socketio.test_client(
        app,
        flask_test_client=app.test_client(),
        auth={"token": issued["token"]},
    )
    created = reconnect_client.emit("room:create", {"token": issued["token"]}, callback=True)

    assert created["ok"] is True
    assert created["user_id"] == issued["user_id"]
    assert created["token"] == issued["token"]
    reconnect_client.disconnect()


def test_game_action_returns_version_conflict_when_expected_version_is_stale():
    app, socketio, store = _build_server()
    host_client, host_auth, created = _auth_and_create_room(socketio, app)
    room_id = created["room_id"]

    started = host_client.emit("room:start_game", {"token": host_auth["token"], "room_id": room_id}, callback=True)
    assert started["ok"] is True

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.current_turn = 0
    room.game.phase = "discard"
    stale_version = room.version - 1

    ack = host_client.emit(
        "game:action",
        {
            "token": host_auth["token"],
            "room_id": room_id,
            "expected_version": stale_version,
            "action": {"type": "discard", "discard_index": 0, "declare_riichi": False},
        },
        callback=True,
    )

    assert ack["ok"] is False
    assert ack["code"] == "VERSION_CONFLICT"
    host_client.disconnect()


def test_room_join_broadcasts_game_state_to_all_connected_clients():
    app, socketio, _store = _build_server()
    host_client, host_auth, created = _auth_and_create_room(socketio, app)
    room_id = created["room_id"]

    # Clear any prior events before join broadcast assertion.
    host_client.get_received()

    guest_client = socketio.test_client(app, flask_test_client=app.test_client())
    guest_auth = guest_client.emit("auth:issue", {}, callback=True)
    assert guest_auth["ok"] is True
    guest_client.get_received()

    join_ack = guest_client.emit(
        "room:join",
        {"token": guest_auth["token"], "room_id": room_id},
        callback=True,
    )
    assert join_ack["ok"] is True

    host_events = host_client.get_received()
    guest_events = guest_client.get_received()

    host_game_state_events = [evt for evt in host_events if evt["name"] == "game:state"]
    guest_game_state_events = [evt for evt in guest_events if evt["name"] == "game:state"]

    assert len(host_game_state_events) >= 1
    assert len(guest_game_state_events) >= 1

    host_client.disconnect()
    guest_client.disconnect()


def test_game_request_state_masks_furiten_for_non_viewer_seats():
    app, socketio, store = _build_server()
    host_client, host_auth, created = _auth_and_create_room(socketio, app)
    room_id = created["room_id"]

    guest_client = socketio.test_client(app, flask_test_client=app.test_client())
    guest_auth = guest_client.emit("auth:issue", {}, callback=True)
    assert guest_auth["ok"] is True

    joined = guest_client.emit(
        "room:join",
        {"token": guest_auth["token"], "room_id": room_id},
        callback=True,
    )
    assert joined["ok"] is True
    assert joined["seat_id"] == 1

    started = host_client.emit("room:start_game", {"token": host_auth["token"], "room_id": room_id}, callback=True)
    assert started["ok"] is True

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.same_turn_furiten = [True, False, True, False]
    room.game.missed_ron_furiten = [False, True, False, True]
    room.game.is_furiten = lambda idx: [True, False, True, False][idx]

    state_ack = guest_client.emit(
        "game:request_state",
        {"token": guest_auth["token"], "room_id": room_id},
        callback=True,
    )
    assert state_ack["ok"] is True
    state = state_ack["state"]
    assert state["viewer_seat_id"] == 1

    assert state["furiten_list"] == [None, False, None, None]
    assert state["same_turn_furiten"] == [None, False, None, None]
    assert state["missed_ron_furiten"] == [None, True, None, None]

    host_client.disconnect()
    guest_client.disconnect()
