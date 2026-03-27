import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game
from mahjong.constants import EAST, SOUTH


def _value_by_player_3900(*args, **kwargs):
    return {
        'valid': True,
        'han': 3,
        'fu': 30,
        'cost': {'main': 3900, 'total': 3900},
        'limit': 'なし',
        'yaku': ['立直'],
    }


def test_double_ron_transfers_points_and_kyotaku_to_first_winner():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    game.current_discarder_id = 0
    game.last_discarded = '5m'
    game.phase = 'call_wait'
    game.pending_calls = [
        {'player_id': 1, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
        {'player_id': 2, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
    ]
    game.kyotaku_riichi = 2
    game.estimate_agari_value = _value_by_player_3900  # type: ignore[assignment]

    first = game.resolve_pending_call(player_id=2, action='ron', tiles=['5m'])
    assert first['action'] == 'waiting'
    assert first['awaiting_call'] is True

    result = game.resolve_pending_call(player_id=1, action='ron', tiles=['5m'])

    assert result['ok'] is True
    assert result['action'] == 'ron'
    assert result['agari'] is True
    assert len(result['winners']) == 2

    # 放銃者0から見た反時計回り順（1 -> 2）で返ること
    assert [w['player_id'] for w in result['winners']] == [1, 2]

    # 既存キーは winners[0] を代表値として返す
    assert result['player_id'] == 1

    # 点数: P0が3900x2支払い、P1は3900+供託2000、P2は3900
    assert game.players[0].points == 17200
    assert game.players[1].points == 30900
    assert game.players[2].points == 28900
    assert game.players[3].points == 25000
    assert game.kyotaku_riichi == 0


def test_triple_ron_is_supported_without_sanchaho_ryukyoku():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 30000

    game.current_discarder_id = 0
    game.last_discarded = '1m'
    game.phase = 'call_wait'
    game.pending_calls = [
        {'player_id': 1, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
        {'player_id': 2, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
        {'player_id': 3, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
    ]
    game.estimate_agari_value = _value_by_player_3900  # type: ignore[assignment]

    game.resolve_pending_call(player_id=2, action='ron', tiles=['1m'])
    game.resolve_pending_call(player_id=3, action='ron', tiles=['1m'])
    result = game.resolve_pending_call(player_id=1, action='ron', tiles=['1m'])

    assert result['ok'] is True
    assert result['action'] == 'ron'
    assert len(result['winners']) == 3
    assert [w['player_id'] for w in result['winners']] == [1, 2, 3]

    # P0が3回分支払い
    assert game.players[0].points == 18300


def test_invalid_ron_action_is_rejected_with_400_style_error_result():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.phase = 'call_wait'
    game.pending_calls = [
        {'player_id': 1, 'calls': {'can_ron': False, 'can_pong': True, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
    ]

    result = game.resolve_pending_call(player_id=1, action='ron', tiles=[])

    assert result['ok'] is False
    assert 'Invalid action' in result['error']


def test_round_progression_keeps_dealer_if_dealer_is_in_winners():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.dealer_id = 1
    game.honba = 2
    game.current_discarder_id = 0
    game.last_discarded = '9p'
    game.phase = 'call_wait'
    game.pending_calls = [
        {'player_id': 1, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
        {'player_id': 2, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
    ]
    game.estimate_agari_value = _value_by_player_3900  # type: ignore[assignment]

    game.resolve_pending_call(player_id=2, action='ron', tiles=['9p'])
    result = game.resolve_pending_call(player_id=1, action='ron', tiles=['9p'])

    assert result['action'] == 'ron'
    assert result['round_result']['dealer_before'] == 1
    assert result['round_result']['dealer_after'] == 1
    assert result['round_result']['honba_before'] == 2
    assert result['round_result']['honba_after'] == 3


def test_round_progression_moves_dealer_when_no_dealer_winner():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.dealer_id = 0
    game.honba = 3
    game.current_discarder_id = 3
    game.last_discarded = '3s'
    game.phase = 'call_wait'
    game.pending_calls = [
        {'player_id': 1, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
        {'player_id': 2, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
    ]
    game.estimate_agari_value = _value_by_player_3900  # type: ignore[assignment]

    game.resolve_pending_call(player_id=2, action='ron', tiles=['3s'])
    result = game.resolve_pending_call(player_id=1, action='ron', tiles=['3s'])

    assert result['action'] == 'ron'
    assert result['round_result']['dealer_before'] == 0
    assert result['round_result']['dealer_after'] == 1
    assert result['round_result']['honba_before'] == 3
    assert result['round_result']['honba_after'] == 0


def test_multi_ron_advances_round_wind_when_dealer_wraps():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.round_wind = EAST
    game.dealer_id = 3
    game.honba = 1
    game.current_discarder_id = 0
    game.last_discarded = '3s'
    game.phase = 'call_wait'
    game.pending_calls = [
        {'player_id': 1, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
        {'player_id': 2, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
    ]
    game.estimate_agari_value = _value_by_player_3900  # type: ignore[assignment]

    game.resolve_pending_call(player_id=2, action='ron', tiles=['3s'])
    result = game.resolve_pending_call(player_id=1, action='ron', tiles=['3s'])

    assert result['action'] == 'ron'
    assert result['round_result']['dealer_before'] == 3
    assert result['round_result']['dealer_after'] == 0
    assert result['round_result']['honba_before'] == 1
    assert result['round_result']['honba_after'] == 0
    assert game.round_wind == SOUTH


def test_end_game_judged_once_after_all_winner_payments():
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
    game.players[0].points = 7000

    game.current_discarder_id = 0
    game.last_discarded = '7m'
    game.phase = 'call_wait'
    game.pending_calls = [
        {'player_id': 1, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
        {'player_id': 2, 'calls': {'can_ron': True, 'can_pong': False, 'can_kan': False, 'can_chow': False}, 'chow_combos': []},
    ]
    game.estimate_agari_value = _value_by_player_3900  # type: ignore[assignment]

    game.resolve_pending_call(player_id=1, action='ron', tiles=['7m'])
    result = game.resolve_pending_call(player_id=2, action='ron', tiles=['7m'])

    assert result['action'] == 'ron'
    assert result.get('is_game_over') is True
    assert game.is_game_over is True
    assert result.get('final_settlement') is not None

    # 両和了者への支払い完了後に終局判定されていること
    assert game.players[0].points == -800
    assert game.players[1].points == 28900
    assert game.players[2].points == 28900
