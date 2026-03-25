# mahjong_Application

このプロジェクトは、麻雀の対局進行、アガり判定、鳴き判定、Web UI、CLI 動作確認を行うアプリケーションです。
ここでは、各ファイルが行う処理と、主な関数やクラスをまとめます。

## 構成の全体像

- 実行入口
  - [webapp.py](webapp.py): Flask のルーティングと Web エンドポイント。
  - [mahjong_cli.py](mahjong_cli.py): CLI でのシミュレーション実行。
  - [mahjong_app.py](mahjong_app.py): 互換 API を提供するラッパー。
- ドメインモデル
  - [models/game.py](models/game.py): ゲーム進行の中核。
  - [models/player.py](models/player.py): プレイヤー状態と鳴き操作。
  - [models/hand.py](models/hand.py): 手牌操作とシャンテン・和了評価。
  - [models/tile_utils.py](models/tile_utils.py): 牌の生成・変換ユーティリティ。
- ロジック
  - [logic/agari.py](logic/agari.py): 和了判定と点数評価。
  - [logic/calls.py](logic/calls.py): ポン・チー・ロン・カン判定。
  - [logic/shanten.py](logic/shanten.py): シャンテン計算。
- 分割済み補助モジュール
  - [models/game_parts/round_state.py](models/game_parts/round_state.py): 風・ドラ・局進行補助。
  - [models/game_parts/settlement.py](models/game_parts/settlement.py): 点数移動・終局精算補助。
  - [web_services/session_store.py](web_services/session_store.py): セッション復元と保存。
  - [web_services/response_builder.py](web_services/response_builder.py): レスポンス整形。

## ファイル別まとめ

### ルート

- [README.md](README.md)
  - 処理内容: プロジェクトの概要、各ファイルの責務を説明。
  - 主な関数: なし。

- [requirements.txt](requirements.txt)
  - 処理内容: 依存パッケージ定義。
  - 主な関数: なし。

- [debug_candidates.py](debug_candidates.py)
  - 処理内容: 鳴き候補プレイヤー順序のデバッグ確認。
  - 主な関数: なし。

- [mahjong_app.py](mahjong_app.py)
  - 処理内容: 旧 API 互換のためのラッパー、簡易シミュレーション。
  - 主な関数: deal, print_hands, simulate_simple_game, run_simulation, main。

- [mahjong_cli.py](mahjong_cli.py)
  - 処理内容: CLI で対局シミュレーションを実行し、進行ログを表示。
  - 主な関数: print_hands, simulate_game, main。

- [webapp.py](webapp.py)
  - 処理内容: Flask ルートの定義、各操作の受付と JSON 応答。
  - 主な関数: reset, debug_tenpai, index, discard, check_calls, apply_call, check_agari, apply_ankan_route。
  - ルート:
    - GET /reset
    - POST /debug_tenpai
    - GET/POST /
    - POST /discard
    - POST /check_calls
    - POST /apply_call
    - POST /check_agari
    - POST /apply_ankan

### logic

- [logic/__init__.py](logic/__init__.py)
  - 処理内容: logic パッケージ初期化。
  - 主な関数: なし。

- [logic/agari.py](logic/agari.py)
  - 処理内容: 和了判定、役・点数評価、テンパイ補助。
  - 主なクラス:
    - AgariChecker
  - 主なメソッド:
    - is_agari, can_win, estimate_hand_value, meld_strings_to_objects, make_tenpai_with_next_win。

- [logic/calls.py](logic/calls.py)
  - 処理内容: ポン・チー・ロン・カン可否の判定、鳴きアクション表現。
  - 主なクラス:
    - CallChecker
    - CallAction
  - 主なメソッド:
    - can_pong, can_chow, can_ron, can_kan, _find_possible_chows, create_meld, to_dict。

- [logic/shanten.py](logic/shanten.py)
  - 処理内容: 通常形、七対子、国士無双を含むシャンテン数計算。
  - 主な関数:
    - calculate_shanten, shanten_standard, shanten_chiitoitsu, shanten_kokushi, _suit_best。

### models

- [models/__init__.py](models/__init__.py)
  - 処理内容: models パッケージ初期化。
  - 主な関数: なし。

- [models/game.py](models/game.py)
  - 処理内容: 対局のメイン制御。ターン進行、鳴き解決、アガり処理、点数移動、シリアライズ。
  - 主なクラス:
    - Game
  - 主なメソッド群:
    - 進行: start_game, process_discard, resolve_pending_call, _execute_highest_priority_call。
    - アガり: check_agari, estimate_agari_value, check_and_calculate_win, check_ron。
    - 鳴き: check_available_calls, apply_pong, apply_chow, apply_kan, apply_ankan, check_available_ankan。
    - 補助: is_furiten, get_agari_tiles, to_dict, to_json_serializable。

- [models/hand.py](models/hand.py)
  - 処理内容: 手牌リスト管理、シャンテン算出、和了評価委譲。
  - 主なクラス:
    - Hand
  - 主なメソッド:
    - add_tile, remove_tile, sort, get_shanten, is_winning, estimate_win_value, to_list。

- [models/player.py](models/player.py)
  - 処理内容: プレイヤー情報管理、捨て牌、鳴き操作、AI の打牌選択。
  - 主なクラス:
    - Player
    - AIPlayer
  - 主なメソッド:
    - Player: discard_tile, call_pong, call_chow, call_kan, get_shanten, to_dict。
    - AIPlayer: choose_discard。

- [models/tile_utils.py](models/tile_utils.py)
  - 処理内容: 牌山生成、ソート、文字列表現変換、カウント配列化。
  - 主な関数:
    - build_wall, get_tile_order, get_tile_index, sort_hand, format_hand_compact, hand_to_counts。

### models/game_parts

- [models/game_parts/__init__.py](models/game_parts/__init__.py)
  - 処理内容: 分割済みマネージャーの公開。
  - 主な関数: なし。

- [models/game_parts/round_state.py](models/game_parts/round_state.py)
  - 処理内容: 風情報、ドラ公開情報、場風進行の責務を集約。
  - 主なクラス:
    - RoundStateManager
  - 主なメソッド:
    - get_revealed_dora_indicators, get_player_wind, get_seat_winds, advance_round_wind。

- [models/game_parts/settlement.py](models/game_parts/settlement.py)
  - 処理内容: 点数移動、供託、和了後進行、終局精算の責務を集約。
  - 主なクラス:
    - SettlementManager
  - 主なメソッド:
    - apply_agari_point_transfer, apply_riichi_deposit, apply_kyotaku_to_winner, apply_agari_round_progression, finalize_game, build_final_settlement。

### web_services

- [web_services/__init__.py](web_services/__init__.py)
  - 処理内容: Web サービス層の公開エントリ。
  - 主な関数: なし。

- [web_services/session_store.py](web_services/session_store.py)
  - 処理内容: Flask セッションと Game 状態の相互変換。
  - 主な関数:
    - get_game_from_session, save_game_to_session。

- [web_services/response_builder.py](web_services/response_builder.py)
  - 処理内容: フロントエンド向け状態 JSON の構築。
  - 主な関数:
    - wind_to_label, build_state_response。

### scripts

- [scripts/smoke_game.py](scripts/smoke_game.py)
  - 処理内容: スモークテスト用の簡易実行スクリプト。
  - 主な関数: なし。

### tests

- [tests/test_agari_tiles_display.py](tests/test_agari_tiles_display.py)
  - 処理内容: 待ち牌表示の回帰テスト。
  - 主な関数: test_get_agari_tiles_returns_waits_for_14_tile_debug_hand。

- [tests/test_agari_wind_dora.py](tests/test_agari_wind_dora.py)
  - 処理内容: 風牌・ドラ関連のアガり評価テスト。
  - 主な関数: テスト関数群。

- [tests/test_call_priority.py](tests/test_call_priority.py)
  - 処理内容: ロン優先、ポン・チー優先順位の解決テスト。
  - 主な関数: _mock_value, test_ron_resolves_immediately_ignoring_other_pending_choices, test_pong_resolves_immediately_when_no_ron_candidate_remains, test_pong_waits_if_unresolved_ron_candidate_exists。

- [tests/test_calls.py](tests/test_calls.py)
  - 処理内容: CallChecker と Game 側の鳴き処理テスト。
  - 主な関数: test_pong_detection, test_chow_detection, test_ron_detection, test_player_call_methods, test_game_calls, main。

- [tests/test_furiten.py](tests/test_furiten.py)
  - 処理内容: フリテン判定とロン不可制御のテスト。
  - 主な関数: test_is_furiten_true_when_wait_in_own_discards, test_furiten_blocks_ron_in_check_available_calls, test_furiten_blocks_ron_in_build_call_options。

- [tests/test_honba_scoring.py](tests/test_honba_scoring.py)
  - 処理内容: 本場加算点のテスト。
  - 主な関数: test_honba_adds_300_per_hand_on_ron, test_honba_adds_100_per_opponent_on_tsumo。

- [tests/test_ippatsu.py](tests/test_ippatsu.py)
  - 処理内容: 一発成立条件、鳴きによる消失、リーチ関連挙動のテスト。
  - 主な関数: test_ippatsu_scoring_enabled_only_when_flag_true, test_ippatsu_is_cleared_when_call_happens, test_riichi_auto_discard_uses_drawn_tile_and_locked_waits, test_riichi_player_can_only_ron_or_pass, test_ron_response_includes_ura_dora_indicator_for_riichi, test_ai_ron_is_auto_resolved_on_discard。

- [tests/test_kan_behavior.py](tests/test_kan_behavior.py)
  - 処理内容: カンによるドラ更新、待ち牌計算、リーチ制限のテスト。
  - 主な関数: test_open_kan_increases_dora_indicator, test_get_agari_tiles_works_with_kan_meld_as_three_tiles, test_cannot_declare_riichi_after_kan_meld。

- [tests/test_make_tenpai_helper.py](tests/test_make_tenpai_helper.py)
  - 処理内容: テンパイ補助生成のテスト。
  - 主な関数: test_make_tenpai_various_hands。

- [tests/test_point_transfers.py](tests/test_point_transfers.py)
  - 処理内容: ツモ・ロン時の点数移動テスト。
  - 主な関数: test_ron_transfers_points_from_discarder_to_winner, test_tsumo_transfers_points_from_all_opponents。

- [tests/test_riichi_kyotaku_endgame.py](tests/test_riichi_kyotaku_endgame.py)
  - 処理内容: リーチ供託、供託精算、終局条件のテスト。
  - 主な関数: _value_ron_3900, test_riichi_deposit_consumes_1000_and_adds_kyotaku, test_kyotaku_is_paid_to_winner_on_ron, test_end_game_when_configured_conditions_are_satisfied, test_dealer_win_does_not_end_game_under_current_rule, test_game_ends_if_any_player_drops_below_zero_after_agari。

- [tests/test_round_progression.py](tests/test_round_progression.py)
  - 処理内容: 連荘、親移動、場風進行のテスト。
  - 主な関数: _always_valid_value, test_dealer_agari_increases_honba_and_keeps_dealer, test_non_dealer_ron_moves_dealer_and_resets_honba, test_round_wind_advances_when_dealer_wraps。

- [tests/test_tanyao.py](tests/test_tanyao.py)
  - 処理内容: 断么九の成立テスト。
  - 主な関数: test_open_tanyao_is_valid_with_open_rule_enabled。

### フロントエンド関連

- [templates/index.html](templates/index.html)
  - 処理内容: Web UI の表示テンプレート。
  - 主な関数: なし。

- [static/styles.css](static/styles.css)
  - 処理内容: Web UI のスタイル定義。
  - 主な関数: なし。

- [static/tiles/](static/tiles/)
  - 処理内容: 牌画像アセット。
  - 主な関数: なし。

### docs と tools

- [docs/ROADMAP.md](docs/ROADMAP.md)
  - 処理内容: 今後の改善計画。
  - 主な関数: なし。

- [tools/convert_svg_to_png.ps1](tools/convert_svg_to_png.ps1)
  - 処理内容: 牌画像の SVG から PNG への変換補助。
  - 主な関数: PowerShell スクリプト。

## 実行方法

PowerShell 例

1. 仮想環境作成
python -m venv .venv

2. 仮想環境有効化
.\.venv\Scripts\Activate.ps1

3. 依存インストール
pip install -r requirements.txt

4. Web 起動
python webapp.py

5. CLI 実行
python mahjong_cli.py
