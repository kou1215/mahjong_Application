import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game


def test_non_riichi_player_can_open_kan_when_requirements_met():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.last_discarded = '5m'
    game.players[1].is_riichi = False
    game.players[1].hand.tiles = ['5m', '5m', '5m', '1p', '2p', '3p', '4p', '6p', '7p', '8p', '1s', '2s', '3s']

    ok = game.apply_kan(player_id=1, tile='5m', is_closed=False)

    assert ok is True


def test_riichi_player_cannot_open_kan_even_if_tiles_match():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.last_discarded = '5m'
    game.players[1].is_riichi = True
    game.players[1].hand.tiles = ['5m', '5m', '5m', '1p', '2p', '3p', '4p', '6p', '7p', '8p', '1s', '2s', '3s']

    ok = game.apply_kan(player_id=1, tile='5m', is_closed=False)

    assert ok is False


def test_ryukyoku_tenpai_payment_moves_points_correctly_for_single_tenpai():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    game.players[0].get_shanten = lambda: 0  # type: ignore[assignment]
    game.players[1].get_shanten = lambda: 1  # type: ignore[assignment]
    game.players[2].get_shanten = lambda: 1  # type: ignore[assignment]
    game.players[3].get_shanten = lambda: 1  # type: ignore[assignment]

    result = game._resolve_exhaustive_draw()

    assert result['action'] == 'ryukyoku'
    assert game.players[0].points == 28000
    assert game.players[1].points == 24000
    assert game.players[2].points == 24000
    assert game.players[3].points == 24000
    assert result['point_movements']


def test_ryukyoku_no_payment_when_all_players_tenpai():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000
        p.get_shanten = lambda: 0  # type: ignore[assignment]

    result = game._resolve_exhaustive_draw()

    assert result['action'] == 'ryukyoku'
    assert result['point_movements'] == []
    assert [p.points for p in game.players] == [25000, 25000, 25000, 25000]


def test_ryukyoku_can_end_game_when_conditions_satisfied():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.set_end_game_conditions(
        require_all_dealers_experienced=True,
        require_all_non_negative_points=True,
        end_on_negative_points=True,
        ignore_dealer_win_for_end=True,
    )
    game.dealer_experience = [True, True, True, True]

    for p in game.players:
        p.points = 25000
        p.get_shanten = lambda: 0  # type: ignore[assignment]

    result = game._resolve_exhaustive_draw()

    assert result.get('is_game_over') is True
    assert game.is_game_over is True
    assert result.get('final_settlement') is not None


def test_ryukyoku_does_not_end_game_when_dealer_experience_not_met():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.set_end_game_conditions(
        require_all_dealers_experienced=True,
        require_all_non_negative_points=True,
        end_on_negative_points=True,
        ignore_dealer_win_for_end=True,
    )
    game.dealer_experience = [True, False, False, False]

    for p in game.players:
        p.points = 25000
    game.players[0].get_shanten = lambda: 0  # type: ignore[assignment]
    game.players[1].get_shanten = lambda: 1  # type: ignore[assignment]
    game.players[2].get_shanten = lambda: 1  # type: ignore[assignment]
    game.players[3].get_shanten = lambda: 1  # type: ignore[assignment]

    result = game._resolve_exhaustive_draw()

    assert result.get('is_game_over', False) is False
    assert result.get('new_hand_started') is True
    assert game.is_game_over is False
