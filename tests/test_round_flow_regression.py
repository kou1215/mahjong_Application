import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game


def test_process_discard_advances_turn_and_draw_when_no_calls():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game._build_call_options = lambda discarder_id, discarded_tile: []  # type: ignore[assignment]

    wall_before = len(game.wall)
    player1_tiles_before = len(game.players[1].hand)

    result = game.process_discard(discard_index=0)

    assert result.get('awaiting_call') is False
    assert game.current_turn == 1
    assert len(game.players[1].hand) == player1_tiles_before + 1
    assert len(game.wall) == wall_before - 1


def test_process_discard_enters_call_wait_when_calls_exist():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game._build_call_options = lambda discarder_id, discarded_tile: [  # type: ignore[assignment]
        {
            'player_id': 1,
            'calls': {'can_ron': False, 'can_pong': True, 'can_kan': False, 'can_chow': False},
            'chow_combos': [],
        }
    ]

    current_turn_before = game.current_turn
    result = game.process_discard(discard_index=0)

    assert result['awaiting_call'] is True
    assert game.phase == 'call_wait'
    assert game.current_turn == current_turn_before
    assert result['available_calls']


def test_resolve_pending_call_pass_advances_turn_when_no_followup_call():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.phase = 'call_wait'
    game.current_turn = 0
    game.last_discarded = '4m'
    game.pending_calls = [
        {
            'player_id': 1,
            'calls': {'can_ron': False, 'can_pong': False, 'can_kan': False, 'can_chow': True},
            'chow_combos': [['2m', '3m', '4m']],
        }
    ]
    game._build_call_options = lambda discarder_id, discarded_tile: []  # type: ignore[assignment]

    result = game.resolve_pending_call(player_id=1, action='pass', tiles=[])

    assert result['ok'] is True
    assert result['action'] == 'pass'
    assert game.phase == 'discard'
    assert game.current_turn == 1


def test_process_discard_rejects_invalid_index():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    raised = False
    try:
        game.process_discard(discard_index=999)
    except ValueError:
        raised = True

    assert raised is True


def test_process_discard_returns_error_when_game_already_over():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()
    game.is_game_over = True

    result = game.process_discard(discard_index=0)

    assert 'error' in result
    assert result['is_game_over'] is True


def test_process_discard_blocks_when_call_resolution_pending():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.phase = 'call_wait'
    game.pending_calls = [{'player_id': 1, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []}]
    game.last_discarded = '9m'

    result = game.process_discard(discard_index=0)

    assert result['error'] == 'Call resolution is pending'
    assert result['awaiting_call'] is True
