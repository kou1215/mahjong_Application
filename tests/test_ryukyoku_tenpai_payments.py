import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from models.game import Game


def _set_tenpai_players(game: Game, tenpai_ids: set[int]) -> None:
    """テンパイプレイヤーを設定する。
    
    実装は player.get_shanten() <= 0 でテンパイを判定するため、
    各プレイヤーの get_shanten メソッドをモックする。
    """
    for pid in range(game.num_players):
        # テンパイプレイヤーは get_shanten() が 0 を返す
        # ノーテンプレイヤーは get_shanten() が 1 を返す
        target_shanten = 0 if pid in tenpai_ids else 1
        game.players[pid].get_shanten = lambda s=target_shanten: s  # type: ignore[assignment]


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


def test_ryukyoku_payment_when_all_players_tenpai():
    """全員テンパイの場合は支払いなし"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    _set_tenpai_players(game, {0, 1, 2, 3})
    game.wall = []

    game._advance_turn_after_no_call()

    # 全員テンパイなので点数は変わらない
    assert game.players[0].points == 25000
    assert game.players[1].points == 25000
    assert game.players[2].points == 25000
    assert game.players[3].points == 25000


def test_ryukyoku_payment_when_all_players_noten():
    """全員ノーテンの場合は支払いなし"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    _set_tenpai_players(game, set())
    game.wall = []

    game._advance_turn_after_no_call()

    # 全員ノーテンなので点数は変わらない
    assert game.players[0].points == 25000
    assert game.players[1].points == 25000
    assert game.players[2].points == 25000
    assert game.players[3].points == 25000


def test_ryukyoku_payment_total_points_conserved():
    """テンパイ料の支払い前後で総点数が保存される（1テンパイ vs 3ノーテン）"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    initial_total = sum(p.points for p in game.players)

    _set_tenpai_players(game, {0})
    game.wall = []

    game._advance_turn_after_no_call()

    final_total = sum(p.points for p in game.players)
    assert initial_total == final_total, f"総点数が保存されていない: {initial_total} -> {final_total}"


def test_ryukyoku_payment_total_points_conserved_two_tenpai():
    """テンパイ料の支払い前後で総点数が保存される（2テンパイ vs 2ノーテン）"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    initial_total = sum(p.points for p in game.players)

    _set_tenpai_players(game, {0, 1})
    game.wall = []

    game._advance_turn_after_no_call()

    final_total = sum(p.points for p in game.players)
    assert initial_total == final_total, f"総点数が保存されていない: {initial_total} -> {final_total}"


def test_ryukyoku_payment_total_points_conserved_three_tenpai():
    """テンパイ料の支払い前後で総点数が保存される（3テンパイ vs 1ノーテン）"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    initial_total = sum(p.points for p in game.players)

    _set_tenpai_players(game, {0, 1, 2})
    game.wall = []

    game._advance_turn_after_no_call()

    final_total = sum(p.points for p in game.players)
    assert initial_total == final_total, f"総点数が保存されていない: {initial_total} -> {final_total}"


def test_ryukyoku_payment_with_uneven_division():
    """割り切れない場合の余りの処理（1テンパイ vs 3ノーテン）"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    for p in game.players:
        p.points = 25000

    _set_tenpai_players(game, {0})
    game.wall = []

    game._advance_turn_after_no_call()

    # 3000点を3ノーテン者で等分：1000点ずつ
    assert game.players[0].points == 28000  # テンパイ者：3000点獲得
    assert game.players[1].points == 24000  # ノーテン者1：1000点支払い
    assert game.players[2].points == 24000  # ノーテン者2：1000点支払い
    assert game.players[3].points == 24000  # ノーテン者3：1000点支払い
    
    # 総点保存の確認
    total = sum(p.points for p in game.players)
    assert total == 100000


def test_ryukyoku_payment_with_high_initial_points():
    """初期点数が異なる場合のテンパイ料支払い"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.players[0].points = 30000
    game.players[1].points = 25000
    game.players[2].points = 25000
    game.players[3].points = 20000

    _set_tenpai_players(game, {0, 1})
    game.wall = []

    game._advance_turn_after_no_call()

    # テンパイ2人：3000 / 2 = 1500点ずつ獲得
    # ノーテン2人：3000 / 2 = 1500点ずつ支払い
    assert game.players[0].points == 31500  # 30000 + 1500
    assert game.players[1].points == 26500  # 25000 + 1500
    assert game.players[2].points == 23500  # 25000 - 1500
    assert game.players[3].points == 18500  # 20000 - 1500
    
    total = sum(p.points for p in game.players)
    assert total == 100000


def test_ryukyoku_payment_with_low_points():
    """点数が低い状態でのテンパイ料支払い"""
    game = Game(num_players=4, human_player_id=0)
    game.start_game()

    game.players[0].points = 5000
    game.players[1].points = 5000
    game.players[2].points = 5000
    game.players[3].points = 80000

    _set_tenpai_players(game, {0})
    game.wall = []

    game._advance_turn_after_no_call()

    # テンパイ1人：3000点獲得
    # ノーテン3人：3000 / 3 = 1000点ずつ支払い
    assert game.players[0].points == 8000  # 5000 + 3000
    assert game.players[1].points == 4000  # 5000 - 1000
    assert game.players[2].points == 4000  # 5000 - 1000
    assert game.players[3].points == 79000  # 80000 - 1000
    
    total = sum(p.points for p in game.players)
    assert total == 95000  # 初期総点100000 - テンパイ料流動なし
