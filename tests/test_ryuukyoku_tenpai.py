import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game


# 聴牌形の13枚手牌（1m-9m の3メンツ + 1p1p1p のメンツ + 3s で単騎待ち）
TENPAI_HAND = ['1m', '2m', '3m', '4m', '5m', '6m', '7m', '8m', '9m', '1p', '1p', '1p', '3s']

# ノーテン形の13枚手牌（バラバラ）
NOTEN_HAND = ['1m', '3m', '5m', '7m', '9m', '1p', '3p', '5p', '7p', '9p', '1s', '3s', '5s']


def _make_game_with_hands(tenpai_ids):
    """指定プレイヤーを聴牌状態にしたゲームを作成する。"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()
    for p in game.players:
        p.points = 25000
        if p.player_id in tenpai_ids:
            p.hand.tiles = list(TENPAI_HAND)
        else:
            p.hand.tiles = list(NOTEN_HAND)
    return game


# ---------------------------------------------------------------------------
# is_tenpai のテスト
# ---------------------------------------------------------------------------

def test_is_tenpai_returns_true_for_tenpai_hand():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()
    game.players[0].hand.tiles = list(TENPAI_HAND)
    assert game.is_tenpai(0) is True


def test_is_tenpai_returns_false_for_noten_hand():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()
    game.players[0].hand.tiles = list(NOTEN_HAND)
    assert game.is_tenpai(0) is False


def test_is_tenpai_invalid_player_returns_false():
    game = Game(num_players=4, human_player_id=0)
    game.start_game()
    assert game.is_tenpai(-1) is False
    assert game.is_tenpai(99) is False


# ---------------------------------------------------------------------------
# _apply_ryuukyoku_tenpai_payments のテスト
# ---------------------------------------------------------------------------

def test_ryuukyoku_0_tenpai_no_payment():
    game = _make_game_with_hands([])  # 全員ノーテン
    result = game._apply_ryuukyoku_tenpai_payments()
    assert result['tenpai_players'] == []
    assert result['point_movements'] == []
    for p in game.players:
        assert p.points == 25000


def test_ryuukyoku_4_tenpai_no_payment():
    game = _make_game_with_hands([0, 1, 2, 3])  # 全員聴牌
    result = game._apply_ryuukyoku_tenpai_payments()
    assert set(result['tenpai_players']) == {0, 1, 2, 3}
    assert result['point_movements'] == []
    for p in game.players:
        assert p.points == 25000


def test_ryuukyoku_1_tenpai_receives_3000():
    """1人聴牌: 他3人から1000点ずつ計3000点受け取る。"""
    game = _make_game_with_hands([0])  # player0 のみ聴牌
    result = game._apply_ryuukyoku_tenpai_payments()

    assert result['tenpai_players'] == [0]
    assert set(result['noten_players']) == {1, 2, 3}
    assert game.players[0].points == 28000  # 25000 + 3000
    assert game.players[1].points == 24000  # 25000 - 1000
    assert game.players[2].points == 24000
    assert game.players[3].points == 24000

    # 移動明細: 3件（1→0, 2→0, 3→0）
    assert len(result['point_movements']) == 3
    froms = [m['from'] for m in result['point_movements']]
    assert sorted(froms) == [1, 2, 3]
    for m in result['point_movements']:
        assert m['to'] == 0
        assert m['amount'] == 1000


def test_ryuukyoku_2_tenpai_each_receives_1500():
    """2人聴牌: 各ノーテンプレイヤーから1500点ずつ受け取る。"""
    game = _make_game_with_hands([0, 1])  # player0, player1 が聴牌
    result = game._apply_ryuukyoku_tenpai_payments()

    assert set(result['tenpai_players']) == {0, 1}
    assert set(result['noten_players']) == {2, 3}
    assert game.players[0].points == 26500  # 25000 + 1500
    assert game.players[1].points == 26500
    assert game.players[2].points == 23500  # 25000 - 1500
    assert game.players[3].points == 23500

    # 移動明細: 4件（2→0, 2→1, 3→0, 3→1）
    assert len(result['point_movements']) == 4
    for m in result['point_movements']:
        assert m['amount'] == 750


def test_ryuukyoku_3_tenpai_noten_pays_3000():
    """3人聴牌: ノーテン1人から聴牌3人が1000点ずつ受け取る。"""
    game = _make_game_with_hands([0, 1, 2])  # player0, 1, 2 が聴牌
    result = game._apply_ryuukyoku_tenpai_payments()

    assert set(result['tenpai_players']) == {0, 1, 2}
    assert result['noten_players'] == [3]
    assert game.players[0].points == 26000  # 25000 + 1000
    assert game.players[1].points == 26000
    assert game.players[2].points == 26000
    assert game.players[3].points == 22000  # 25000 - 3000

    # 移動明細: 3件（3→0, 3→1, 3→2）
    assert len(result['point_movements']) == 3
    for m in result['point_movements']:
        assert m['from'] == 3
        assert m['to'] in {0, 1, 2}
        assert m['amount'] == 1000


def test_ryuukyoku_result_includes_points_snapshot():
    game = _make_game_with_hands([0])
    result = game._apply_ryuukyoku_tenpai_payments()
    assert result['points_before'] == [25000, 25000, 25000, 25000]
    assert result['points_after'] == [28000, 24000, 24000, 24000]


# ---------------------------------------------------------------------------
# 飛び（マイナス点）によるゲーム終了テスト
# ---------------------------------------------------------------------------

def test_ryuukyoku_negative_points_ends_game():
    """聴牌料支払いで0点未満になった場合はゲーム終了。"""
    game = _make_game_with_hands([0])  # player0 のみ聴牌
    # ノーテンの1人が残り500点しかない（支払い1000点でマイナスになる）
    game.players[1].points = 500
    # 残りのノーテンは通常点数
    game.players[2].points = 25000
    game.players[3].points = 25000
    game.players[0].points = 25000

    # 山をすべて消費してryuukyokuを発生させる
    game.wall = []
    game.current_turn = 3  # 次のターンで_advance_turn_after_no_callを呼ぶと player0 に
    game._advance_turn_after_no_call()

    assert game.is_game_over is True
    assert game.final_settlement is not None
    assert game._pending_ryuukyoku is not None
    assert game._pending_ryuukyoku.get('is_game_over') is True
