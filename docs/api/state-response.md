# State Response Contract

最終更新: 2026-03-27
対象: `/discard`, `/apply_call`, `/check_agari`, `/apply_ankan`, `/debug_tenpai`

このドキュメントは `build_state_response()` が返すJSONキーを定義します。

## 共通キー

| キー | 型 | 説明 |
|---|---|---|
| `current_turn` | number | 現在の手番プレイヤーID |
| `phase` | string | `discard` or `call_wait` |
| `points` | number[] | 各プレイヤー持ち点 |
| `round_wind` | number | 場風（定数） |
| `round_wind_label` | string | 場風（表示用） |
| `dealer_id` | number | 親プレイヤーID |
| `honba` | number | 本場数 |
| `kyotaku_riichi` | number | 供託本数 |
| `seat_winds` | number[] | 座風（定数） |
| `seat_wind_labels` | string[] | 座風（表示用） |
| `awaiting_call` | boolean | 鳴き待ち中か |
| `discarded_tile` | string \| null | 直近の捨て牌 |
| `discarder_id` | number \| null | 捨て牌プレイヤーID |
| `available_calls` | object[] | 鳴き候補 |
| `next_draw` | string \| null | 次ツモ牌（ある場合） |
| `wall_count` | number | 山牌残数 |
| `remaining_draws` | number | 残りツモ回数 |
| `is_game_over` | boolean | 終局したか |
| `hands` | string[][] | 手牌 |
| `discards` | string[][] | 捨て牌 |
| `shanten_list` | number[] | シャンテン数 |
| `dora_indicator` | string \| null | 現在のドラ表示牌 |
| `dora_indicators` | string[] | 公開済みドラ表示牌一覧 |
| `melds` | object[][] | 副露情報 |
| `agari_tiles` | string[][] | 待ち牌一覧 |
| `can_riichi` | boolean | Player0がリーチ可能か |
| `is_riichi` | boolean[] | 各プレイヤーのリーチ状態 |
| `ippatsu_eligible` | boolean[] | 一発有効状態 |
| `furiten_list` | boolean[] | 総合フリテン状態（簡易/同巡内/見逃しのOR） |
| `same_turn_furiten` | boolean[] | 同巡内フリテン状態 |
| `missed_ron_furiten` | boolean[] | 見逃しフリテン状態 |
| `available_ankan_tiles` | string[] | Player0の暗槓候補 |
| `can_tsumo_agari` | boolean | Player0がツモ和了可能か |

## 条件付きキー

| キー | 型 | 出現条件 |
|---|---|---|
| `ok` | boolean | アクション実行結果 |
| `action` | string | 実行アクション（`pass`/`ron`/`pong`/`chow`/`kan`/`ankan`/`ryukyoku`） |
| `error` | string | エラー時 |
| `agari` | boolean | 和了判定結果 |
| `type` | string | `ron` / `ryukyoku` など |
| `player_id` | number | 和了者など |
| `win_tile` | string | 和了牌 |
| `value` | object | 点数計算結果 |
| `ura_dora_indicator` | string | リーチ和了時 |
| `new_hand_started` | boolean | 局が継続した場合 |
| `point_movements` | object[] | 点数移動内訳 |
| `points_before` | number[] | 移動前点数 |
| `points_after` | number[] | 移動後点数 |
| `final_settlement` | object | 終局精算情報 |
| `tenpai_players` | number[] | 流局時 |
| `noten_players` | number[] | 流局時 |

## エラーレスポンス

Web APIエラーは次の形式に統一されます。

```json
{
  "error": "人間向けメッセージ",
  "code": "MACHINE_READABLE_CODE"
}
```

主な `code`:
- `NO_GAME`
- `INVALID_PARAMS`
- `INVALID_DISCARD`
- `GAME_RULE_ERROR`
- `CALL_FAILED`
- `MISSING_WIN_TILE`
- `ANKAN_FAILED`
