from models.game import Game
from web_services.response_builder import build_state_response
from web_services.room_store import RoomStore


def test_check_agari_uses_13_tiles_plus_win_tile_path():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    # 14枚なら各候補で「13枚手 + 和了牌」として評価されることを検証する。
    game.players[0].hand.tiles = [
        "1m", "2m", "3m", "4m", "5m", "6m", "7m",
        "8m", "9m", "2p", "3p", "4p", "5s", "5s",
    ]

    seen_lengths = []

    def _fake_can_win(hand_tiles, win_tile, melds=None, is_tsumo=False, **kwargs):
        seen_lengths.append(len(hand_tiles))
        return len(hand_tiles) == 13

    game._agari_checker.can_win = _fake_can_win  # type: ignore[assignment]

    assert game.check_agari(0) is True
    assert seen_lengths
    assert all(length == 13 for length in seen_lengths)


def test_process_discard_rejects_riichi_without_tenpai():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.current_turn = 0
    game.phase = "discard"
    game.players[0].hand.tiles = [
        "1m", "1m", "2m", "4m", "6m", "8m", "1p",
        "3p", "5p", "7p", "9p", "E", "S", "W",
    ]

    result = game.process_discard(discard_index=0, declare_riichi=True)

    assert result.get("error") == "Cannot declare riichi without tenpai"
    assert game.players[0].is_riichi is False


def test_http_state_uses_game_can_declare_riichi():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.current_turn = 0
    game.phase = "discard"
    game.can_declare_riichi = lambda pid: pid == 0  # type: ignore[assignment]

    state = build_state_response(game, {})

    assert state["can_riichi"] is True


def test_room_snapshot_uses_game_can_declare_riichi():
    store = RoomStore(secret_key="test-secret")
    issued = store.issue_user_token()
    user_id = store.verify_user_token(issued["token"])

    created = store.create_room(user_id=user_id, sid="sid-host")
    room_id = created["room_id"]
    store.start_game(room_id=room_id, user_id=user_id)

    room = store._get_room(room_id)  # noqa: SLF001
    room.game.current_turn = 0
    room.game.phase = "discard"
    room.game.can_declare_riichi = lambda pid: pid == 0  # type: ignore[assignment]

    state = store.snapshot_for_viewer(room_id=room_id, user_id=user_id)

    assert state["viewer_seat_id"] == 0
    assert state["can_riichi"] is True
