import os

from flask import Flask, render_template, request, session, redirect, url_for, jsonify
from flask_socketio import SocketIO
from models.game import Game
from models.tile_utils import format_hand_compact
from logic.calls import CallChecker
from web_services import (
	build_state_response,
	get_game_from_session,
	save_game_to_session,
	wind_to_label,
)
from web_services.room_store import RoomStore
from web_services.socket_handlers import register_socket_handlers

app = Flask(__name__)
# セッション用のシークレットキー（本番ではより安全な値に）
app.secret_key = 'your_secret_key_here'
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')
room_store = RoomStore(secret_key=app.secret_key)
register_socket_handlers(socketio, room_store)
WEB_DEBUG_LOG = os.environ.get('MAHJONG_WEB_DEBUG', '0') == '1'


def debug_log(message: str) -> None:
	if WEB_DEBUG_LOG:
		print(message)


def error_response(message: str, status_code: int = 400, code: str | None = None):
	payload = {'error': message}
	if code:
		payload['code'] = code
	return jsonify(payload), status_code


def _extract_room_id_from_request() -> str:
	room_id = request.form.get('room_id')
	if room_id:
		return str(room_id).strip().upper()

	payload = request.get_json(silent=True)
	if isinstance(payload, dict):
		json_room_id = payload.get('room_id')
		if json_room_id:
			return str(json_room_id).strip().upper()

	return ''


def _reject_room_http_action_if_needed():
	room_id = _extract_room_id_from_request()
	if room_id:
		return error_response(
			'ルーム対局中の操作はSocket経由のみ対応です。接続復旧後に再試行してください。',
			status_code=409,
			code='SOCKET_REQUIRED',
		)
	return None


@app.route('/reset')
def reset():
	session.clear()
	return redirect(url_for('index'))


@app.route('/debug_tenpai', methods=['POST'])
def debug_tenpai():
	"""デバッグ用: Player0 に聴牌配牌を与えて局を再構成"""
	game = get_game_from_session()
	if game is None:
		return error_response('ゲームが開始されていません。', code='NO_GAME')

	try:
		game.start_debug_tenpai_for_player0()
	except ValueError as e:
		return error_response(str(e), code='INVALID_DEBUG_HAND')

	save_game_to_session(game)
	return jsonify(build_state_response(game, {'ok': True, 'action': 'debug_tenpai'}))


@app.route('/debug_ryukyoku', methods=['POST'])
def debug_ryukyoku():
	"""デバッグ用: 山を3枚だけ残すように削減（流局を間近にする）"""
	game = get_game_from_session()
	if game is None:
		return jsonify({'error': 'No game in progress'}), 400

	# 山の枚数を3枚だけ残すように削減
	if len(game.wall) > 3:
		game.wall = game.wall[:3]

	save_game_to_session(game)
	return jsonify(build_state_response(game, {'ok': True, 'action': 'debug_ryukyoku'}))


@app.route('/', methods=['GET', 'POST'])
def index():
	hands_view = None

	# ゲーム状態を取得または新規作成
	game = get_game_from_session()
	if game is None:
		game = Game(num_players=4, human_player_id=0)
		game.start_game()
		save_game_to_session(game)

	# hands_viewの作成
	hands_view = []
	for player in game.players:
		shanten_val = player.get_shanten()
		debug_log(f"[DEBUG] Player {player.player_id}: shanten={shanten_val}, hand={player.hand.to_list()}")
		hands_view.append({
			'player': player.player_id,
			'tiles': player.hand.to_list(),
			'shanten': shanten_val,
			'compact': format_hand_compact(player.hand.to_list()),
			'discards': player.discards,
			'melds': player.melds,
			'agari_tiles': game.get_agari_tiles(player.player_id),
		})

	agari_tiles_view = [game.get_agari_tiles(i) for i in range(game.num_players)]

	# can_riichi判定を追加
	player0 = game.players[0]
	can_riichi = (
		game.current_turn == 0 and
		game.phase == 'discard' and
		not getattr(player0, 'is_riichi', False) and
		getattr(player0, 'is_menzen', len(player0.melds) == 0) and
		player0.get_shanten() <= 0
	)

	return render_template(
		'index.html',
		turns=0,
		hands_view=hands_view,
		discards=[p.discards for p in game.players],
		melds=[p.melds for p in game.players],
		shanten_list=[p.get_shanten() for p in game.players],
		agari_tiles=[game.get_agari_tiles(i) for i in range(game.num_players)],
		current_turn=game.current_turn,
		phase=game.phase,
		pending_calls=game.pending_calls,
		last_discarded=game.last_discarded,
		agari_tiles_view=agari_tiles_view,
		dora_indicator=game.dora_indicator,
		dora_indicators=game.get_revealed_dora_indicators(),
		round_wind=game.round_wind,
		round_wind_label=wind_to_label(game.round_wind),
		dealer_id=game.dealer_id,
		honba=game.honba,
		seat_winds=game.get_seat_winds(),
		seat_wind_labels=[wind_to_label(w) for w in game.get_seat_winds()],
		remaining_draws=max(0, len(game.wall)),
		points=[p.points for p in game.players],
		kyotaku_riichi=game.kyotaku_riichi,
		final_settlement=game.final_settlement,
		can_riichi=can_riichi,
		available_ankan_tiles=game.check_available_ankan(0),
		can_tsumo_agari=game.check_agari(0),
		is_riichi=[p.is_riichi for p in game.players],
		ippatsu_eligible=getattr(game, 'ippatsu_eligible', [False] * game.num_players),
		furiten_list=[game.is_furiten(i) for i in range(game.num_players)],
	)


# 新しいルート: /discard
@app.route('/discard', methods=['POST'])
def discard():
	reject = _reject_room_http_action_if_needed()
	if reject is not None:
		return reject

	# セッションからゲーム状態を取得
	game = get_game_from_session()
	if game is None:
		return error_response('ゲームが開始されていません。', code='NO_GAME')


	# Player 0 の捨て牌（他プレイヤーはAI自動）
	try:
		player_id = int(request.form.get('player_id', game.current_turn))
		discard_index = int(request.form.get('discard_index'))
		declare_riichi = request.form.get('declare_riichi', 'false').lower() == 'true'
	except (TypeError, ValueError):
		return error_response('入力パラメータが不正です。', code='INVALID_PARAMS')

	if player_id != game.current_turn:
		return error_response(f'現在の手番は Player {game.current_turn} です。', code='NOT_YOUR_TURN')

	try:
		result = game.process_discard(discard_index, declare_riichi=declare_riichi)
	except ValueError as e:
		return error_response(str(e), code='INVALID_DISCARD')
	if result.get('error'):
		return error_response(result.get('error'), code='GAME_RULE_ERROR')

	# デバッグ用: Player 0のリーチフラグ状態を出力
	debug_log('--- DEBUG: Player 0 Riichi Status After Discard ---')
	debug_log(f"Flag in Object: {game.players[0].is_riichi}")
	debug_log('--------------------------------------------------')
	# ゲーム状態をセッションに保存
	save_game_to_session(game)
	return jsonify(build_state_response(game, result))


@app.route('/check_calls', methods=['POST'])
def check_calls():
	"""捨て牌に対する各プレイヤーの鳴き可否を返す（フロントがボタン表示に使用）"""
	game = get_game_from_session()
	if game is None:
		return error_response('ゲームが開始されていません。', code='NO_GAME')

	discarded = request.json.get('discarded')
	if not discarded:
		return error_response('discarded は必須です。', code='MISSING_DISCARDED')

	results = []
	for pid in range(len(game.players)):
		if pid == game.human_player_id:
			continue
		calls = game.check_available_calls(pid, discarded)
		calls['can_kan'] = CallChecker.can_kan(game.players[pid].hand.to_list(), discarded)
		results.append({'player_id': pid, 'calls': calls})

	return jsonify({'discarded': discarded, 'results': results})


@app.route('/apply_call', methods=['POST'])
def apply_call():
	"""フロントから鳴き実行（pong/chow/kan/ron/pass）を受け付ける"""
	reject = _reject_room_http_action_if_needed()
	if reject is not None:
		return reject

	game = get_game_from_session()
	if game is None:
		return error_response('ゲームが開始されていません。', code='NO_GAME')
	payload = request.get_json(silent=True) or {}

	try:
		player_id = int(payload.get('player_id'))
		action = payload.get('action')
		tiles = payload.get('tiles', [])
	except Exception:
		return error_response('入力パラメータが不正です。', code='INVALID_PARAMS')

	result = game.resolve_pending_call(player_id=player_id, action=action, tiles=tiles)
	if not result.get('ok', False):
		return error_response(result.get('error', '鳴き処理に失敗しました。'), code='CALL_FAILED')

	save_game_to_session(game)
	return jsonify(build_state_response(game, result))


# 新しいルート: /check_agari
@app.route('/check_agari', methods=['POST'])
def check_agari():
	"""アガり判定と点数計算"""
	reject = _reject_room_http_action_if_needed()
	if reject is not None:
		return reject

	game = get_game_from_session()
	if game is None:
		return error_response('ゲームが開始されていません。', code='NO_GAME')
	payload = request.get_json(silent=True) or {}

	try:
		player_id = int(payload.get('player_id', 0))
		win_tile = payload.get('win_tile')
		is_tsumo = payload.get('is_tsumo', True)
		is_riichi = payload.get('is_riichi', False)
	except (TypeError, ValueError):
		return error_response('入力パラメータが不正です。', code='INVALID_PARAMS')

	if not win_tile:
		return error_response('win_tile は必須です。', code='MISSING_WIN_TILE')

	# アガり判定＋点数計算＋裏ドラ
	win_result = game.check_and_calculate_win(player_id, win_tile, is_tsumo, is_riichi=is_riichi)
	win_result['is_tsumo'] = is_tsumo
	save_game_to_session(game)
	return jsonify(build_state_response(game, win_result))

# 暗槓の処理エンドポイント
@app.route('/apply_ankan', methods=['POST'])
def apply_ankan_route():
	"""暗槓の処理を行うエンドポイント"""
	reject = _reject_room_http_action_if_needed()
	if reject is not None:
		return reject

	game = get_game_from_session()
	if game is None:
		return error_response('ゲームが開始されていません。', code='NO_GAME')
	payload = request.get_json(silent=True) or {}

	try:
		player_id = int(payload.get('player_id', 0))
		tile = payload.get('tile')
	except (TypeError, ValueError):
		return error_response('入力パラメータが不正です。', code='INVALID_PARAMS')

	if not tile:
		return error_response('tile は必須です。', code='MISSING_TILE')

	# 既存の apply_kan を is_closed=True（暗槓）として流用する。
	success = game.apply_kan(player_id, tile, is_closed=True)
	if not success:
		return error_response('暗槓を実行できませんでした。', code='ANKAN_FAILED')

	player = game.players[player_id]
	next_draw = player.hand.to_list()[-1] if player.hand.to_list() else None

	save_game_to_session(game)
	return jsonify(build_state_response(game, {'ok': True, 'action': 'ankan', 'next_draw': next_draw}))

if __name__ == '__main__':
	socketio.run(app, debug=True)
