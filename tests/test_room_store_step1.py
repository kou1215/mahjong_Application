from web_services.room_store import RoomStore, RoomStoreError


def _create_host(store: RoomStore):
    issued = store.issue_user_token()
    user_id = store.verify_user_token(issued["token"])
    return user_id


def test_create_room_uses_readable_short_code():
    store = RoomStore(secret_key="test-secret")
    host = _create_host(store)

    created = store.create_room(user_id=host, sid="sid-host")

    assert len(created["room_id"]) == 6
    assert created["room_id"].isalnum()
    assert created["room_id"] == created["room_id"].upper()
    assert created["seat_id"] == 0


def test_only_host_can_start_and_ai_is_auto_filled():
    store = RoomStore(secret_key="test-secret")
    host = _create_host(store)
    guest = _create_host(store)

    created = store.create_room(user_id=host, sid="sid-host")
    room_id = created["room_id"]
    store.join_room(room_id=room_id, user_id=guest, sid="sid-guest")

    try:
        store.start_game(room_id=room_id, user_id=guest)
        assert False, "guest should not be allowed to start"
    except RoomStoreError as exc:
        assert exc.code == "HOST_ONLY_ACTION"

    result = store.start_game(room_id=room_id, user_id=host)
    assert result["status"] == "playing"

    host_state = store.snapshot_for_viewer(room_id=room_id, user_id=host)
    assert host_state["status"] == "playing"
    assert host_state["viewer_seat_id"] == 0


def test_reconnect_within_grace_and_viewer_masking():
    store = RoomStore(secret_key="test-secret")
    host = _create_host(store)
    guest = _create_host(store)

    created = store.create_room(user_id=host, sid="sid-host")
    room_id = created["room_id"]
    joined = store.join_room(room_id=room_id, user_id=guest, sid="sid-guest")
    assert joined["seat_id"] == 1

    store.mark_disconnected("sid-guest")
    rejoined = store.join_room(room_id=room_id, user_id=guest, sid="sid-guest-2")
    assert rejoined["reconnected"] is True
    assert rejoined["seat_id"] == 1

    store.start_game(room_id=room_id, user_id=host)
    guest_state = store.snapshot_for_viewer(room_id=room_id, user_id=guest)

    # Viewer自身の手牌は見えるが、他家は裏面でマスクされる。
    for seat_id, hand in enumerate(guest_state["hands"]):
        if seat_id == guest_state["viewer_seat_id"]:
            assert hand
        else:
            assert all(tile == "back" for tile in hand)

    for key in ["furiten_list", "same_turn_furiten", "missed_ron_furiten"]:
        values = guest_state[key]
        for seat_id, value in enumerate(values):
            if seat_id == guest_state["viewer_seat_id"]:
                assert isinstance(value, bool)
            else:
                assert value is None


def test_call_action_requires_pending_eligibility_and_increments_version():
    store = RoomStore(secret_key="test-secret")
    host = _create_host(store)
    guest = _create_host(store)

    created = store.create_room(user_id=host, sid="sid-host")
    room_id = created["room_id"]
    store.join_room(room_id=room_id, user_id=guest, sid="sid-guest")
    store.start_game(room_id=room_id, user_id=host)

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.phase = "call_wait"
    room.game.pending_calls = [{"player_id": 0, "calls": {"can_ron": True}}]

    def _fake_resolve_pending_call(player_id, action, tiles):
        assert player_id == 0
        assert action == "pass"
        return {"ok": True, "action": "pass", "awaiting_call": False}

    room.game.resolve_pending_call = _fake_resolve_pending_call
    before_version = room.version

    result = store.apply_call_action(
        room_id=room_id,
        user_id=host,
        action="pass",
        tiles=[],
        expected_version=before_version,
    )
    assert result["action"] == "pass"
    assert result["version"] == before_version + 1

    try:
        store.apply_call_action(
            room_id=room_id,
            user_id=guest,
            action="pass",
            tiles=[],
            expected_version=result["version"],
        )
        assert False, "guest should not be eligible when not in pending_calls"
    except RoomStoreError as exc:
        assert exc.code == "UNAUTHORIZED_ACTION"


def test_ankan_and_tsumo_actions_enforce_version_and_turn():
    store = RoomStore(secret_key="test-secret")
    host = _create_host(store)

    created = store.create_room(user_id=host, sid="sid-host")
    room_id = created["room_id"]
    store.start_game(room_id=room_id, user_id=host)

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.current_turn = 0
    room.game.phase = "discard"

    def _fake_apply_kan(player_id, tile, is_closed=False):
        assert player_id == 0
        assert tile == "1m"
        assert is_closed is True
        return True

    room.game.apply_kan = _fake_apply_kan
    before_version = room.version

    ankan_result = store.apply_ankan_action(
        room_id=room_id,
        user_id=host,
        tile="1m",
        expected_version=before_version,
    )
    assert ankan_result["action"] == "ankan"
    assert ankan_result["version"] == before_version + 1

    try:
        store.apply_ankan_action(
            room_id=room_id,
            user_id=host,
            tile="1m",
            expected_version=before_version,
        )
        assert False, "stale version must fail"
    except RoomStoreError as exc:
        assert exc.code == "VERSION_CONFLICT"

    room.game.current_turn = 0
    room.game.phase = "discard"
    room.game.check_agari = lambda player_id: player_id == 0
    room.game.check_and_calculate_win = lambda player_id, win_tile, is_tsumo, is_riichi: {
        "agari": True,
        "player_id": player_id,
        "win_tile": win_tile,
    }

    tsumo_result = store.apply_tsumo_action(
        room_id=room_id,
        user_id=host,
        win_tile="2p",
        expected_version=ankan_result["version"],
    )
    assert tsumo_result["action"] == "tsumo"
    assert tsumo_result["version"] == ankan_result["version"] + 1
