import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game


def _set_tenpai_players(game: Game, tenpai_ids: set[int]) -> None:
    game.get_agari_tiles = lambda pid: ['1m'] if pid in tenpai_ids else []  # type: ignore[assignment]


def test_ryukyoku_payment_when_one_player_tenpai():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    _set_tenpai_players(game, {0})
    game.wall = []

    game._advance_turn_after_no_call()

    assert game.players[0].points == 28000
    assert game.players[1].points == 24000
    assert game.players[2].points == 24000
    assert game.players[3].points == 24000


def test_ryukyoku_payment_when_two_players_tenpai():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    _set_tenpai_players(game, {0, 1})
    game.wall = []

    game._advance_turn_after_no_call()

    assert game.players[0].points == 26500
    assert game.players[1].points == 26500
    assert game.players[2].points == 23500
    assert game.players[3].points == 23500


def test_ryukyoku_payment_when_three_players_tenpai():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    _set_tenpai_players(game, {0, 1, 2})
    game.wall = []

    game._advance_turn_after_no_call()

    assert game.players[0].points == 26000
    assert game.players[1].points == 26000
    assert game.players[2].points == 26000
    assert game.players[3].points == 22000


def test_ryukyoku_payment_can_end_game_on_negative_points():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000
    game.players[3].points = 2000

    _set_tenpai_players(game, {0, 1, 2})
    game.wall = []

    game._advance_turn_after_no_call()

    assert game.players[3].points == -1000
    assert game.is_game_over is True
    assert game.final_settlement is not None
