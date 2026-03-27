import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game
from web_services.response_builder import build_state_response


def test_build_state_response_includes_winners_and_round_result_for_multi_ron():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    result = {
        'ok': True,
        'action': 'ron',
        'agari': True,
        'player_id': 1,
        'win_tile': '5m',
        'value': {
            'valid': True,
            'han': 3,
            'fu': 30,
            'cost': {'main': 3900, 'total': 3900},
            'limit': 'なし',
            'yaku': ['立直'],
        },
        'point_movements': [{'from': 0, 'to': 1, 'amount': 3900}],
        'winners': [
            {
                'player_id': 1,
                'win_tile': '5m',
                'value': {'valid': True, 'han': 3, 'fu': 30, 'cost': {'main': 3900, 'total': 3900}, 'limit': 'なし', 'yaku': ['立直']},
                'point_movements': [{'from': 0, 'to': 1, 'amount': 3900}],
            },
            {
                'player_id': 2,
                'win_tile': '5m',
                'value': {'valid': True, 'han': 2, 'fu': 40, 'cost': {'main': 3900, 'total': 3900}, 'limit': 'なし', 'yaku': ['役牌']},
                'point_movements': [{'from': 0, 'to': 2, 'amount': 3900}],
            },
        ],
        'round_result': {
            'discarder_id': 0,
            'kyotaku_receiver': 1,
            'total_point_movements': [
                {'from': 0, 'to': 1, 'amount': 3900},
                {'from': 0, 'to': 2, 'amount': 3900},
            ],
            'dealer_before': 0,
            'dealer_after': 1,
            'honba_before': 0,
            'honba_after': 0,
        },
    }

    response = build_state_response(game, result)

    assert 'winners' in response
    assert len(response['winners']) == 2
    assert response['winners'][0]['player_id'] == 1
    assert response['winners'][1]['player_id'] == 2
    assert 'round_result' in response
    assert response['round_result']['kyotaku_receiver'] == 1
