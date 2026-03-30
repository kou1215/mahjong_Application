import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game


def test_is_furiten_true_when_wait_in_own_discards():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    # 1p待ちのテンパイ形（111m 234m 567m 789m 11p）
    game.players[1].hand.tiles = ['1m', '1m', '1m', '2m', '3m', '4m', '5m', '6m', '7m', '8m', '9m', '1p', '1p']
    game.players[1].discards = ['1p']

    assert game.is_furiten(1) is True


def test_furiten_blocks_ron_in_check_available_calls():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.players[1].hand.tiles = ['1m', '1m', '1m', '2m', '3m', '4m', '5m', '6m', '7m', '8m', '9m', '1p', '1p']
    game.players[1].discards = ['1p']

    calls = game.check_available_calls(1, '1p')
    assert calls['can_ron'] is False


def test_furiten_blocks_ron_in_build_call_options():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.players[1].hand.tiles = ['1m', '1m', '1m', '2m', '3m', '4m', '5m', '6m', '7m', '8m', '9m', '1p', '1p']
    game.players[1].discards = ['1p']

    options = game._build_call_options(discarder_id=0, discarded_tile='1p')
    entry = next(item for item in options if item['player_id'] == 1)
    assert entry['calls']['can_ron'] is False


def test_same_turn_furiten_blocks_ron_in_check_available_calls():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.players[1].hand.tiles = ['1m', '1m', '1m', '2m', '3m', '4m', '5m', '6m', '7m', '8m', '9m', '1p', '1p']
    game.same_turn_furiten[1] = True

    calls = game.check_available_calls(1, '1p')
    assert calls['can_ron'] is False


def test_same_turn_furiten_is_cleared_on_next_draw():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.players[1].hand.tiles = ['1m', '1m', '1m', '2m', '3m', '4m', '5m', '6m', '7m', '8m', '9m', '1p', '1p']
    game.same_turn_furiten[1] = True
    game.current_turn = 0

    drawn = game._advance_turn_after_no_call()

    assert drawn is not None
    assert game.current_turn == 1
    assert game.same_turn_furiten[1] is False


def test_pass_on_ron_sets_missed_ron_furiten():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.phase = 'call_wait'
    game.pending_calls = [
        {
            'player_id': 1,
            'calls': {
                'can_ron': True,
                'can_pong': False,
                'can_kan': False,
                'can_chow': False,
            },
            'chow_combos': [],
        }
    ]

    result = game.resolve_pending_call(1, 'pass')

    assert result['ok'] is True
    assert game.missed_ron_furiten[1] is True


def test_missed_ron_furiten_is_cleared_on_next_discard():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.missed_ron_furiten[1] = True
    game.current_turn = 1
    game.phase = 'discard'

    game.process_discard(0)

    assert game.missed_ron_furiten[1] is False
