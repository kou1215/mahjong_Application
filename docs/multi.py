=== Multiplayer Readiness Report (2026-03-31) ===

[M1] Critical - Shared room state
  Status : DONE (Step1)
  Evidence:
    - web_services/room_store.py
    - web_services/socket_handlers.py
    - 4人同室で共有プレイ確認済み

[M2] Critical - 4-seat human participation model
  Status : DONE (Step1 scope)
  Done:
    - room作成/参加時に複数human seatを割当
    - 開始時に不足席をAI補完

[M3] Critical - Action authorization (seat ownership)
  Status : MOSTLY DONE
  Done:
    - discard/call/ankan/tsumo で user_id -> seat_id 検証
    - host-only start, turn checks, pending-call eligibility checks
    - Room参加中のHTTP互換ルートに guard を追加（room_id付きHTTPは拒否）
  Remaining:
    - 旧HTTPルート自体は互換のため残存（single-mode向け）

[M4] Critical - Hand info leakage
  Status : PARTIAL
  Done:
    - RoomStore snapshotで viewer以外の手牌を back マスク
    - shanten_list を viewer以外 None 化
  Remaining:
    - 初期HTML bootstrapの設計余地（完全なviewer-only初期化を次段で強化）

[M5] High - Player0 fixed UI assumptions
  Status : MOSTLY DONE
  Done:
    - discard/call/ankan/tsumo 送信は viewer_seat_id + room/version 前提へ移行
    - room panel, turn gating の主要分岐は viewer_seat_id 基準
    - actual seat -> visual seat マッピングを導入（手牌/捨て牌/副露/ステータス表示）
    - viewerの手牌を常に下段中央（tiles-row-0）へ表示
  Remaining:
    - 目視回帰確認（seat=1/2/3 のローカル複数クライアント検証）

[M6] High - Concurrency and version control
  Status : DONE (Socket actions)
  Done:
    - room lock + expected_version 検証
    - VERSION_CONFLICT 応答
    - 成功時 version increment

=== Implemented in this iteration ===
1) game:action を discard/call/ankan/tsumo へ拡張
2) RoomStore に apply_call_action/apply_ankan_action/apply_tsumo_action を追加
3) Socket ackに action result を含め、UIで agari/ryukyoku 表示を継続
4) tests/test_room_store_step1.py を拡張
5) tests/test_socket_handlers_actions.py を新規追加
6) game-ui.js に座席マッピングを導入し、viewer基準で常時下段中央表示に対応
7) index.html を4席DOM常時レンダリングへ整理し、viewer/roomメタデータをbootstrapへ追加
8) Room対局時にHTTPフォールバックを停止し、サーバ側でも room_id 付きHTTP操作を拒否
9) tests/test_webapp_room_http_guard.py を追加（HTTP guardの4ルート検証）
10) tests/test_socket_handlers_actions.py を拡張（auth/version conflict/broadcast 検証）

=== Test Snapshot ===
- Targeted:
  - python -m pytest -q tests/test_room_store_step1.py tests/test_socket_handlers_actions.py
  - 8 passed
- Full suite:
  - 既知失敗のみ継続: tests/test_ryukyoku_tenpai_payments.py

=== Next Implementation Targets ===
1) UI手動回帰（seat=1/2/3、鳴き待ち/リーチ/暗槓/ツモの表示と操作）
2) HTTP互換ルートの完全廃止可否を判断（single-mode運用方針に合わせる）
3) Socket経路の長時間再接続シナリオ（disconnect/rejoin grace）を統合テスト化

=== Manual Reproduction & Verification: Headless Tenpai Issue ===

目的:
  「雀頭がない(ヘッドレス)聴牌で、リーチ不可/ツモ和了不可になる」事象が修正済みであることをUIとAPIの両面で確認する。

前提:
  - 実装済み修正:
    - models/game.py: can_declare_riichi 追加
    - models/game.py: process_discard に聴牌チェック追加
    - models/game.py: check_agari を 13枚+和了牌評価に修正
    - web_services/response_builder.py / web_services/room_store.py: can_riichi を共通化

手順A: 自動テストでの確認
  1) 以下を実行:
     python -m pytest -q tests/test_headless_tenpai_fix.py tests/test_kan_behavior.py tests/test_ippatsu.py tests/test_room_store_step1.py tests/test_socket_handlers_actions.py
  2) 期待結果:
     - 26 passed

手順B: UIでの目視確認（single-mode）
  1) アプリ起動:
     python webapp.py
  2) ブラウザでトップページを開く。
  3) デバッグ配牌 or 任意操作で「1面子不足ではなく雀頭なしのテンパイ形」を作る。
  4) 自分の手番で discard フェーズにいることを確認。
  5) 期待結果:
     - リーチ可能な打牌がある場合、リーチボタンが表示される。
     - リーチ宣言後、待ち牌ツモ時にツモ和了アクションが有効になる。

手順C: 不正リーチ拒否の確認（API）
  1) テンパイ未満の手牌状態を作る。
  2) /discard に declare_riichi=true で送信。
  3) 期待結果:
     - エラー: Cannot declare riichi without tenpai
     - is_riichi は false のまま

手順D: Room(Socket)経路の確認
  1) 卓を作成し、必要なら別クライアントで join。
  2) game:request_state を取得。
  3) 期待結果:
     - can_riichi が single-mode と同じ基準で計算される。
     - 修正前の「ヘッドレス聴牌なのに can_riichi=false」の再発がない。

受け入れ基準:
  - check_agari と get_agari_tiles の整合が取れている。
  - リーチ可否判定が HTTP/Socket で一致している。
  - テンパイ未満のサーバ側リーチ拒否が有効。
