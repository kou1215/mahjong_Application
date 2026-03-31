"""
ゲーム全体の管理
"""
from typing import List, Optional, Dict, Any

from models.tile_utils import build_wall
from models.player import Player, AIPlayer
from models.game_parts import RoundStateManager, SettlementManager
from logic.agari import AgariChecker
from logic.calls import CallChecker, CallAction
from mahjong.constants import EAST, SOUTH, WEST, NORTH



class Game:
	"""麻雀ゲーム全体を管理するクラス"""

	DEBUG_PLAYER0_TENPAI_HAND = [
		'1m', '1m', '1m', '2m', '2m', '2m', '3m', '3m', '3m',
		'1p', '1p', '1p', '5p', '6p',
	]

	def check_available_ankan(self, player_id: int) -> List[str]:
		"""
		指定プレイヤーが暗槓可能な牌一覧を返す
		"""
		if player_id < 0 or player_id >= len(self.players):
			return []
		player = self.players[player_id]
		hand_tiles = player.hand.to_list()
		candidates = set([t for t in hand_tiles if hand_tiles.count(t) >= 4])
		return list(candidates)

	def can_declare_riichi(self, player_id: int) -> bool:
		"""指定プレイヤーが現在の手番でリーチ宣言可能かを返す。"""
		if player_id < 0 or player_id >= len(self.players):
			return False

		player = self.players[player_id]
		if self.current_turn != player_id or self.phase != 'discard':
			return False
		if getattr(player, 'is_riichi', False):
			return False
		if not getattr(player, 'is_menzen', len(player.melds) == 0):
			return False
		if player.points < 1000:
			return False

		hand_tiles = player.hand.to_list()
		meld_tiles_count = self._effective_meld_tiles_count(player.melds)
		expected_concealed = 14 - meld_tiles_count
		if len(hand_tiles) != expected_concealed:
			return False

		# 14枚状態から1枚切った結果で待ち牌が1つでもあればテンパイ。
		seen: set[str] = set()
		for idx, tile in enumerate(hand_tiles):
			if tile in seen:
				continue
			seen.add(tile)
			reduced = list(hand_tiles)
			reduced.pop(idx)
			if self._compute_wait_tiles_from_hand(reduced, player.melds):
				return True
		return False

	def apply_ankan(self, player_id: int, tile: str) -> bool:
		"""
		暗槓を適用
		Args:
			player_id: プレイヤーID
			tile: 暗槓する牌
		Returns:
			成功ならTrue
		"""
		if player_id < 0 or player_id >= len(self.players):
			return False
		player = self.players[player_id]
		if getattr(player, 'is_riichi', False):
			return False
		# 暗槓は手牌に4枚必要
		if player.hand.to_list().count(tile) < 4:
			return False
		ok = player.call_kan(tile, is_closed=True)
		if ok:
			self.ippatsu_eligible = [False] * self.num_players
			self.kan_count += 1
			next_dora_idx = 4 + 2 * self.kan_count
			if self.dead_wall and next_dora_idx < len(self.dead_wall):
				self.dora_indicator = self.dead_wall[next_dora_idx]
			# カンをしたプレイヤーに番が移る
			self.current_turn = player_id
			# 補充牌を1枚ツモさせる（山があれば）
			if self.wall:
				repl = self.wall.pop()
				self._clear_same_turn_furiten_on_draw(player_id)
				player.add_tile(repl)
		return ok

	def __init__(self, num_players: int = 4, human_player_id: int = 0):
		"""
		Args:
			num_players: プレイヤー数（デフォルト: 4）
			human_player_id: 人間プレイヤーのID
		"""
		self.num_players = num_players
		self.human_player_id = human_player_id
		self.players: List[Player] = []
		self.wall: List[str] = []
		self.dead_wall: List[str] = []  # 王牌
		self.dora_indicator: Optional[str] = None  # ドラ表示牌
		self.round_wind: int = EAST  # 場風（mahjong.constants の EAST/SOUTH/... を使用）
		self.dealer_id: int = 0  # 現在の親
		self.honba: int = 0  # 本場
		self.kyotaku_riichi: int = 0  # 供託リーチ棒本数
		self.kan_count: int = 0  # この局で成立したカン数
		self.current_turn = 0
		self.is_game_over = False
		self.final_settlement: Optional[Dict[str, Any]] = None
		self.dealer_experience: List[bool] = [False] * self.num_players
		self.end_game_config: Dict[str, bool] = {
			'require_all_dealers_experienced': True,
			'require_all_non_negative_points': True,
			'end_on_negative_points': True,
			'ignore_dealer_win_for_end': True,
		}
		self._round_state = RoundStateManager(self)
		self._settlement = SettlementManager(self)
		self._agari_checker = AgariChecker()
		self._call_checker = CallChecker()
		self.last_discarded: Optional[str] = None
		self.phase: str = 'discard'  # discard | call_wait
		self.pending_calls: List[Dict[str, Any]] = []
		self.passed_callers: List[int] = []
		self._initialize_players()
		# 鳴き判定用の状態
		self.current_discarder_id: Optional[int] = None
		self.current_candidates: List[int] = []
		self.current_candidate_idx: int = 0
		self.received_calls: Dict[str, Dict[str, Any]] = {}
		self.ippatsu_eligible: List[bool] = [False] * self.num_players
		self.riichi_locked_hands: List[Optional[List[str]]] = [None] * self.num_players
		self.riichi_wait_tiles: List[List[str]] = [[] for _ in range(self.num_players)]
		self.same_turn_furiten: List[bool] = [False] * self.num_players
		self.missed_ron_furiten: List[bool] = [False] * self.num_players
		self.last_ryukyoku_result: Optional[Dict[str, Any]] = None
		if 0 <= self.dealer_id < self.num_players:
			self.dealer_experience[self.dealer_id] = True

	def set_end_game_conditions(
		self,
		require_all_dealers_experienced: bool = True,
		require_all_non_negative_points: bool = True,
		end_on_negative_points: bool = True,
		ignore_dealer_win_for_end: bool = True,
	) -> None:
		"""終局条件設定を更新する。"""
		self.end_game_config = {
			'require_all_dealers_experienced': bool(require_all_dealers_experienced),
			'require_all_non_negative_points': bool(require_all_non_negative_points),
			'end_on_negative_points': bool(end_on_negative_points),
			'ignore_dealer_win_for_end': bool(ignore_dealer_win_for_end),
		}

	def _get_end_game_config(self) -> Dict[str, bool]:
		"""現在の終局条件設定を返す。"""
		return self._settlement.get_end_game_config()

	def _mark_dealer_experience(self, dealer_id: int) -> None:
		"""指定プレイヤーが親を経験済みであることを記録する。"""
		self._settlement.mark_dealer_experience(dealer_id)

	def _should_end_game_after_agari(self, winner_id: int, winner_was_dealer: bool) -> bool:
		"""和了後に終局すべきかを設定に基づいて判定する。"""
		return self._settlement.should_end_game_after_agari(winner_was_dealer)

	def _build_final_settlement(self) -> Dict[str, Any]:
		"""終局時の精算情報（順位・最終点・差分）を作成する。"""
		return self._settlement.build_final_settlement()

	def _finalize_game(self) -> Dict[str, Any]:
		"""終局処理を確定して精算情報を返す。"""
		return self._settlement.finalize_game()

	def _initialize_players(self) -> None:
		"""プレイヤーを初期化"""
		for i in range(self.num_players):
			if i == self.human_player_id:
				self.players.append(Player(i, is_ai=False))
			else:
				self.players.append(AIPlayer(i))

	def start_game(self) -> None:
		"""新規対局を開始"""
		full_wall = build_wall()
		for player in self.players:
			player.hand.tiles = []
			player.discards = []
			player.melds = []  # 新形式でのみ追加される
			player.is_riichi = False
		self.current_turn = self.dealer_id
		self.is_game_over = False
		self.final_settlement = None
		self.last_discarded = None
		self.phase = 'discard'
		self.pending_calls = []
		self.passed_callers = []
		self.current_discarder_id = None
		self.received_calls = {}
		self.ippatsu_eligible = [False] * self.num_players
		self.riichi_locked_hands = [None] * self.num_players
		self.riichi_wait_tiles = [[] for _ in range(self.num_players)]
		self.same_turn_furiten = [False] * self.num_players
		self.missed_ron_furiten = [False] * self.num_players
		self.last_ryukyoku_result = None
		self.kan_count = 0
		self._mark_dealer_experience(self.dealer_id)

		# 王牌（dead_wall）を山札の最後14枚から切り出す
		self.dead_wall = full_wall[-14:]
		self.wall = full_wall[:-14]

		# ドラ表示牌（王牌の5枚目、インデックス4）
		self.dora_indicator = self.dead_wall[4] if len(self.dead_wall) >= 5 else None

		# 裏ドラ表示牌（通常はドラ表示牌の隣、インデックス5）
		self.ura_dora_indicator = self.dead_wall[5] if len(self.dead_wall) >= 6 else None

		# 各プレイヤーに13枚配牌
		for _ in range(13):
			for p in self.players:
				if self.wall:
					p.add_tile(self.wall.pop())

		# 親に1枚多く与える
		if self.wall:
			self.players[self.dealer_id].add_tile(self.wall.pop())

	def start_debug_tenpai_for_player0(self) -> None:
		"""デバッグ用: Player0 に聴牌形の固定配牌を与えて局を開始する。"""
		full_wall = build_wall()
		target_hand = list(self.DEBUG_PLAYER0_TENPAI_HAND)

		for tile in target_hand:
			if tile not in full_wall:
				raise ValueError(f"Debug hand tile is unavailable: {tile}")
			full_wall.remove(tile)

		for player in self.players:
			player.hand.tiles = []
			player.discards = []
			player.melds = []  # 新形式でのみ追加される
			player.is_riichi = False

		self.dealer_id = 0
		self.current_turn = 0
		self.is_game_over = False
		self.last_discarded = None
		self.phase = 'discard'
		self.pending_calls = []
		self.passed_callers = []
		self.current_discarder_id = None
		self.received_calls = {}
		self.ippatsu_eligible = [False] * self.num_players
		self.riichi_locked_hands = [None] * self.num_players
		self.riichi_wait_tiles = [[] for _ in range(self.num_players)]
		self.same_turn_furiten = [False] * self.num_players
		self.missed_ron_furiten = [False] * self.num_players
		self.last_ryukyoku_result = None
		self.kan_count = 0

		self.dead_wall = full_wall[-14:]
		self.wall = full_wall[:-14]
		self.dora_indicator = self.dead_wall[4] if len(self.dead_wall) >= 5 else None
		self.ura_dora_indicator = self.dead_wall[5] if len(self.dead_wall) >= 6 else None

		self.players[0].hand.tiles = list(target_hand)
		self.players[0].hand.sort()

		for pid in range(1, self.num_players):
			for _ in range(13):
				if self.wall:
					self.players[pid].add_tile(self.wall.pop())

	def _effective_meld_tiles_count(self, melds) -> int:
		"""和了計算上の副露枚数を返す（カンは3枚相当として扱う）。"""
		# meldsがdict型ならtilesだけ抽出
		meld_list = [m["tiles"] if isinstance(m, dict) else m for m in melds]
		count = 0
		for meld in meld_list:
			if len(meld) == 4:
				count += 3
			else:
				count += len(meld)
		return count

	def _get_revealed_dora_indicators(self) -> List[str]:
		"""この局で有効なドラ表示牌一覧を返す（カン分含む）。"""
		return self._round_state.get_revealed_dora_indicators()

	def get_revealed_dora_indicators(self) -> List[str]:
		"""公開用: 現在公開されているドラ表示牌一覧を返す。"""
		return self._get_revealed_dora_indicators()

	def get_player_wind(self, player_id: int) -> int:
		"""プレイヤーの座風を返す。親を東として時計回りに割り当てる。"""
		return self._round_state.get_player_wind(player_id)

	def get_seat_winds(self) -> List[int]:
		"""全プレイヤーの座風一覧を返す。"""
		return self._round_state.get_seat_winds()

	def _advance_round_wind(self) -> None:
		"""場風を1つ進める（東→南→西→北）。"""
		self._round_state.advance_round_wind()

	def _apply_agari_round_progression(self, winner_id: int) -> None:
		"""アガリ後の局進行（連荘/親移動/本場）を適用する。"""
		self._settlement.apply_agari_round_progression(winner_id)

	def _apply_agari_round_progression_for_winners(self, winner_ids: List[int]) -> None:
		"""複数和了時の局進行を適用する。親和了者がいれば連荘。"""
		self._settlement.apply_agari_round_progression_for_winners(winner_ids)

	def _ordered_players_from_discarder(self) -> List[int]:
		"""放銃者の次家から反時計回り順でプレイヤーIDを返す。"""
		if self.current_discarder_id is None:
			return list(range(self.num_players))
		return [
			(self.current_discarder_id + offset) % self.num_players
			for offset in range(1, self.num_players)
		]

	def _order_winners_from_discarder(self, winner_ids: List[int]) -> List[int]:
		"""和了者を放銃者基準の反時計回り順で整列する。"""
		order = self._ordered_players_from_discarder()
		winner_set = set(winner_ids)
		return [pid for pid in order if pid in winner_set]

	def _can_ron_with_value(self, player_id: int, discarded_tile: str) -> Dict[str, Any]:
		"""ロン可否を役有りまで含めて判定し、成立時の打点情報も返す。"""
		if player_id < 0 or player_id >= len(self.players):
			return {'can_ron': False, 'value': None}
		if self.is_furiten(player_id):
			return {'can_ron': False, 'value': None}

		player = self.players[player_id]
		player_melds = [m['tiles'] if isinstance(m, dict) else m for m in player.melds]
		shape_ok = self._call_checker.can_ron(
			player.hand.to_list(),
			discarded_tile,
			self._agari_checker,
			melds=player_melds,
		)
		if not shape_ok:
			return {'can_ron': False, 'value': None}

		value = self.estimate_agari_value(
			player_id,
			discarded_tile,
			is_tsumo=False,
			is_riichi=getattr(player, 'is_riichi', False),
			is_ippatsu=self.ippatsu_eligible[player_id],
		)
		if not value or not bool(value.get('valid')):
			return {'can_ron': False, 'value': value}
		return {'can_ron': True, 'value': value}

	def _build_points_snapshot(self) -> List[int]:
		"""現在の全プレイヤー持ち点を返す。"""
		return self._settlement.build_points_snapshot()

	def _apply_riichi_deposit(self, player_id: int) -> bool:
		"""リーチ供託を支払い、成功時は True を返す。"""
		return self._settlement.apply_riichi_deposit(player_id)

	def _apply_kyotaku_to_winner(self, winner_id: int) -> Optional[Dict[str, int]]:
		"""供託リーチ棒を和了者へ渡す。"""
		return self._settlement.apply_kyotaku_to_winner(winner_id)

	def _get_wait_tiles_for_furiten(self, player_id: int) -> List[str]:
		"""フリテン判定用の待ち牌を返す。リーチ時は固定待ちを優先する。"""
		if player_id < 0 or player_id >= len(self.players):
			return []
		if self.riichi_wait_tiles[player_id]:
			return list(self.riichi_wait_tiles[player_id])
		return self.get_agari_tiles(player_id)

	def _is_discard_furiten(self, player_id: int) -> bool:
		"""捨て牌に待ち牌が含まれる簡易フリテンを判定する。"""
		if player_id < 0 or player_id >= len(self.players):
			return False

		player = self.players[player_id]
		if not player.discards:
			return False

		wait_tiles = self._get_wait_tiles_for_furiten(player_id)
		if not wait_tiles:
			return False

		discard_set = set(player.discards)
		return any(tile in discard_set for tile in wait_tiles)

	def _update_same_turn_furiten_on_discard(self, player_id: int, discarded_tile: str) -> None:
		"""打牌後、待ち牌を切っていれば同巡フリテンを立てる。"""
		if player_id < 0 or player_id >= len(self.players):
			return
		wait_tiles = set(self._get_wait_tiles_for_furiten(player_id))
		self.same_turn_furiten[player_id] = discarded_tile in wait_tiles

	def _clear_same_turn_furiten_on_draw(self, player_id: int) -> None:
		"""次ツモ時に同巡フリテンを解除する。"""
		if 0 <= player_id < self.num_players:
			self.same_turn_furiten[player_id] = False

	def _clear_missed_ron_furiten_on_discard(self, player_id: int) -> None:
		"""自分の次巡打牌時に見逃しフリテンを解除する。"""
		if 0 <= player_id < self.num_players:
			self.missed_ron_furiten[player_id] = False

	def _is_player_tenpai(self, player_id: int) -> bool:
		"""通常の聴牌判定（和了可能な待ち牌が1つ以上あるか）を返す。"""
		if player_id < 0 or player_id >= self.num_players:
			return False
		return len(self.get_agari_tiles(player_id)) > 0

	def _apply_ryukyoku_tenpai_payments(self) -> Dict[str, Any]:
		"""流局時のノーテン罰符（計3000点）を適用する。
		
		ルール：
		- テンパイ者とノーテン者がいる場合のみ適用
		- ノーテン者が非テンパイ者から3000点を等分で受け取る
		- テンパイ者がノーテン者に等分で3000点を支払う
		"""
		tenpai_ids = [pid for pid in range(self.num_players) if self._is_player_tenpai(pid)]
		noten_ids = [pid for pid in range(self.num_players) if pid not in tenpai_ids]

		movements: List[Dict[str, int]] = []
		tenpai_count = len(tenpai_ids)
		noten_count = len(noten_ids)

		# テンパイ者がいない、またはテンパイ者のみの場合は支払いなし
		if tenpai_count == 0 or noten_count == 0:
			return {
				'tenpai_ids': tenpai_ids,
				'noten_ids': noten_ids,
				'movements': movements,
			}

		# テンパイ者が4人（全員テンパイ）の場合も支払いなし
		if tenpai_count == self.num_players:
			return {
				'tenpai_ids': tenpai_ids,
				'noten_ids': noten_ids,
				'movements': movements,
			}

		# 总支付額は3000点固定
		total_payment = 3000
		
		# ノーテン者からの徴収
		payment_per_noten = total_payment // noten_count
		remainder_from_noten = total_payment % noten_count
		
		# テンパイ者への支払い
		gain_per_tenpai = total_payment // tenpai_count
		remainder_to_tenpai = total_payment % tenpai_count

		# ノーテン者から点数を徴収（余りは最後のノーテン者から）
		for idx, pid in enumerate(noten_ids):
			deduction = payment_per_noten
			if idx == len(noten_ids) - 1:
				deduction += remainder_from_noten
			self.players[pid].points -= deduction

		# テンパイ者に点数を配分（余りは最初のテンパイ者へ）
		for idx, pid in enumerate(tenpai_ids):
			gain = gain_per_tenpai
			if idx == 0:
				gain += remainder_to_tenpai
			self.players[pid].points += gain

		# 個別の移金記録を作成
		for from_pid in noten_ids:
			for to_pid in tenpai_ids:
				# ノーテン1人あたりの支払いをテンパイ者数で等分
				amount_per_transfer = payment_per_noten // tenpai_count
				movements.append({'from': from_pid, 'to': to_pid, 'amount': amount_per_transfer})

		return {
			'tenpai_ids': tenpai_ids,
			'noten_ids': noten_ids,
			'movements': movements,
		}

	def _handle_ryukyoku_by_wall_exhaustion(self) -> None:
		"""山切れ流局を統一処理で解決し、結果を保持する。"""
		self.last_ryukyoku_result = self._resolve_exhaustive_draw()

	def _apply_agari_point_transfer(
		self,
		winner_id: int,
		value: Dict[str, Any],
		is_tsumo: bool,
		loser_id: Optional[int] = None,
	) -> List[Dict[str, int]]:
		"""アガリ時の点数移動を適用し、移動内訳を返す。"""
		return self._settlement.apply_agari_point_transfer(
			winner_id,
			value,
			is_tsumo,
			loser_id=loser_id,
		)

	def _build_call_options(self, discarder_id: int, discarded_tile: str) -> List[Dict[str, Any]]:
		"""捨て牌に対する鳴き候補（プレイヤー別）を作成"""
		raw_options: List[Dict[str, Any]] = []
		next_player = (discarder_id + 1) % self.num_players

		for i in range(1, self.num_players):
			pid = (discarder_id + i) % self.num_players
			player = self.players[pid]
			ron_info = self._can_ron_with_value(pid, discarded_tile)
			calls = {
				'can_pong': self._call_checker.can_pong(player.hand.to_list(), discarded_tile),
				'can_kan': self._call_checker.can_kan(player.hand.to_list(), discarded_tile),
				'can_ron': bool(ron_info.get('can_ron')),
				'can_chow': False,
			}

			# リーチ中はロン以外の行動不可
			if getattr(player, 'is_riichi', False):
				calls['can_pong'] = False
				calls['can_kan'] = False
				calls['can_chow'] = False

			chow_combos: List[List[str]] = []
			if pid == next_player and not getattr(player, 'is_riichi', False):
				calls['can_chow'] = self._call_checker.can_chow(player.hand.to_list(), discarded_tile)
				if calls['can_chow']:
					chow_combos = self.find_chow_combinations(pid, discarded_tile)

			if any([calls['can_pong'], calls['can_kan'], calls['can_ron'], calls['can_chow']]):
				raw_options.append({
					'player_id': pid,
					'calls': calls,
					'chow_combos': chow_combos,
				})

		if not raw_options:
			return []
		return raw_options

	def _auto_resolve_ai_ron_if_needed(self) -> Optional[Dict[str, Any]]:
		"""鳴き待ちがAIのみで、誰かがロン可能なら自動で解決する。"""
		if self.phase != 'call_wait' or not self.pending_calls:
			return None

		eligible_ids = [entry['player_id'] for entry in self.pending_calls]
		# 人間プレイヤーが選択可能な場合は自動解決しない
		if any(not self.players[pid].is_ai for pid in eligible_ids):
			return None

		ron_entries = [entry for entry in self.pending_calls if entry['calls'].get('can_ron')]
		if not ron_entries:
			return None

		self.received_calls = {}
		for entry in self.pending_calls:
			pid = entry['player_id']
			if entry['calls'].get('can_ron'):
				self.received_calls[str(pid)] = {
					'action': 'ron',
					'tiles': [self.last_discarded] if self.last_discarded else [],
				}
			else:
				self.received_calls[str(pid)] = {'action': 'pass', 'tiles': []}

		return self._execute_highest_priority_call()

	def _consume_ryukyoku_result(self) -> Optional[Dict[str, Any]]:
		"""流局結果を一度だけ取り出す。"""
		result = self.last_ryukyoku_result
		self.last_ryukyoku_result = None
		return result

	def _resolve_exhaustive_draw(self) -> Dict[str, Any]:
		"""流局（荒牌平局）時のテンパイ料・局進行・終局判定を適用する。"""
		points_before = self._build_points_snapshot()
		tenpai_players = [pid for pid in range(self.num_players) if self.players[pid].get_shanten() <= 0]
		noten_players = [pid for pid in range(self.num_players) if pid not in tenpai_players]

		point_movements = self._settlement.apply_ryukyoku_tenpai_payments(tenpai_players)
		self._settlement.apply_ryukyoku_round_progression(tenpai_players)

		result: Dict[str, Any] = {
			'ok': True,
			'action': 'ryukyoku',
			'type': 'ryukyoku',
			'agari': False,
			'tenpai_players': tenpai_players,
			'noten_players': noten_players,
			'point_movements': point_movements,
			'points_before': points_before,
			'points_after': self._build_points_snapshot(),
			'kyotaku_riichi': self.kyotaku_riichi,
		}

		if self._settlement.should_end_game_after_ryukyoku():
			result['is_game_over'] = True
			result['final_settlement'] = self._finalize_game()
		else:
			self.start_game()
			result['new_hand_started'] = True

		result['wall_count'] = len(self.wall)
		result['remaining_draws'] = max(len(self.wall), 0)
		return result

	def _advance_turn_after_no_call(self) -> Optional[str]:
		"""鳴きなし確定後に次プレイヤーへ進めてツモ。引いた牌を返す。"""
		self.current_turn = (self.current_turn + 1) % self.num_players
		if not self.wall:
			self._handle_ryukyoku_by_wall_exhaustion()
			return None

		drawn_tile = self.wall.pop()
		self._clear_same_turn_furiten_on_draw(self.current_turn)
		self.players[self.current_turn].add_tile(drawn_tile)
		return drawn_tile

	def _can_tsumo_with_drawn_tile(self, player_id: int, drawn_tile: str) -> bool:
		"""リーチ時に固定した待ち牌と照合してツモ和了可能か判定。"""
		if player_id < 0 or player_id >= len(self.players):
			return False

		# リーチ時に固定した待ち牌がある場合はそれを優先する
		if self.riichi_wait_tiles[player_id]:
			return drawn_tile in self.riichi_wait_tiles[player_id]

		player = self.players[player_id]
		melds = self._agari_checker.meld_strings_to_objects([m["tiles"] if isinstance(m, dict) else m for m in player.melds])
		player_wind = self.get_player_wind(player_id)
		return self._agari_checker.can_win(
			hand_tiles=player.hand.to_list(),
			win_tile=drawn_tile,
			melds=melds,
			is_tsumo=True,
			player_wind=player_wind,
			round_wind=self.round_wind,
		)

	def _compute_wait_tiles_from_hand(self, hand_tiles: List[str], melds) -> List[str]:
		"""13枚手牌（＋副露）から待ち牌一覧を算出する。"""
		meld_list = [m["tiles"] if isinstance(m, dict) else m for m in melds]
		candidates = ['1m','2m','3m','4m','5m','6m','7m','8m','9m',
					  '1p','2p','3p','4p','5p','6p','7p','8p','9p',
					  '1s','2s','3s','4s','5s','6s','7s','8s','9s',
					  'E','S','W','N','P','F','C']
		winners: List[str] = []
		for candidate in candidates:
			if self._agari_checker.is_agari(hand_tiles + [candidate], melds=meld_list):
				winners.append(candidate)
		return winners

	def _auto_discard_after_riichi_if_needed(self, drawn_tile: Optional[str]) -> Dict[str, Any]:
		"""リーチ者のツモ後、非和了牌なら自動ツモ切りして必要なら鳴き待ちへ遷移。"""
		auto_log: List[Dict[str, Any]] = []

		while drawn_tile is not None and not self.is_game_over:
			pid = self.current_turn
			player = self.players[pid]
			if not getattr(player, 'is_riichi', False):
				break

			if self._can_tsumo_with_drawn_tile(pid, drawn_tile):
				# 和了牌を引いた場合は自動打牌せず、UIからアガり判定できるように止める
				break

			hand_list = player.hand.to_list()
			if drawn_tile in hand_list:
				discard_idx = max(i for i, t in enumerate(hand_list) if t == drawn_tile)
			else:
				discard_idx = len(player.hand) - 1
			self._clear_missed_ron_furiten_on_discard(pid)
			discarded_tile = player.discard_tile(discard_idx)
			self._update_same_turn_furiten_on_discard(pid, discarded_tile)
			self.ippatsu_eligible[pid] = False
			self.last_discarded = discarded_tile
			self.current_discarder_id = pid
			self.passed_callers = []
			self.received_calls = {}
			auto_log.append({'player': pid, 'discarded': discarded_tile})

			available_calls = self._build_call_options(pid, discarded_tile)
			if available_calls:
				self.phase = 'call_wait'
				self.pending_calls = available_calls
				auto_result = self._auto_resolve_ai_ron_if_needed()
				if auto_result is not None:
					return auto_result
				return {
					'awaiting_call': True,
					'available_calls': available_calls,
					'discarded_tile': discarded_tile,
					'discarder_id': pid,
					'auto_log': auto_log,
				}

			drawn_tile = self._advance_turn_after_no_call()
			ryukyoku_result = self._consume_ryukyoku_result()
			if ryukyoku_result is not None:
				ryukyoku_result['auto_log'] = auto_log
				return ryukyoku_result
			self.phase = 'discard'
			self.pending_calls = []
			self.last_discarded = None
			self.current_discarder_id = None

		return {
			'awaiting_call': False,
			'next_draw': drawn_tile,
			'auto_log': auto_log,
		}

	def get_current_player(self) -> Player:
		"""現在のターンのプレイヤーを取得"""
		return self.players[self.current_turn % self.num_players]

	def process_discard(self, discard_index: int, drew_tile: Optional[str] = None, declare_riichi: bool = False) -> Dict[str, Any]:
		"""
		現在ターンのプレイヤーの打牌を処理し、鳴き割り込みを判定する。
		
		Args:
			discard_index: 捨てる牌のインデックス
			drew_tile: プレイヤーが引いた牌（Webから提供）
			declare_riichi: リーチ宣言かどうか
		
		Returns:
			ターン処理結果の辞書
		"""
		if self.is_game_over:
			return {'error': 'Game is already over', 'is_game_over': True}

		if self.phase == 'call_wait':
			return {
				'error': 'Call resolution is pending',
				'awaiting_call': True,
				'available_calls': self.pending_calls,
				'discarded_tile': self.last_discarded,
			}

		current_player = self.get_current_player()
		discarder_id = self.current_turn

		# リーチ後は自動ツモ切り（ツモ牌を自動で捨てる）
		if current_player.is_riichi and drew_tile is not None:
			hand_list = current_player.hand.to_list()
			if drew_tile in hand_list:
				discard_index = max(i for i, t in enumerate(hand_list) if t == drew_tile)
			else:
				discard_index = len(current_player.hand) - 1

		if discard_index < 0 or discard_index >= len(current_player.hand):
			raise ValueError(f"Invalid discard index: {discard_index}")

		# 門前判定は暗槓以外の副露があるかで判定
		if declare_riichi and not current_player.is_menzen:
			return {
				'error': 'Cannot declare riichi after calling melds',
				'current_turn': self.current_turn,
				'phase': self.phase,
			}
		if declare_riichi and current_player.points < 1000:
			return {
				'error': 'Not enough points to declare riichi',
				'current_turn': self.current_turn,
				'phase': self.phase,
			}
		if declare_riichi:
			proposed_hand = current_player.hand.to_list()
			proposed_hand.pop(discard_index)
			if not self._compute_wait_tiles_from_hand(proposed_hand, current_player.melds):
				return {
					'error': 'Cannot declare riichi without tenpai',
					'current_turn': self.current_turn,
					'phase': self.phase,
				}

		# リーチ宣言があれば状態を更新
		if declare_riichi:
			current_player.is_riichi = True
			self.ippatsu_eligible[discarder_id] = True
			self._apply_riichi_deposit(discarder_id)
		elif current_player.is_riichi:
			# リーチ後最初の自摸番を消化したら一発権は消える
			self.ippatsu_eligible[discarder_id] = False

		self._clear_missed_ron_furiten_on_discard(discarder_id)
		discarded_tile = current_player.discard_tile(discard_index)
		if declare_riichi:
			self.riichi_locked_hands[discarder_id] = current_player.hand.to_list()
			self.riichi_wait_tiles[discarder_id] = self._compute_wait_tiles_from_hand(
				self.riichi_locked_hands[discarder_id],
				current_player.melds,
			)
		self._update_same_turn_furiten_on_discard(discarder_id, discarded_tile)
		self.last_discarded = discarded_tile
		self.current_discarder_id = discarder_id
		self.passed_callers = []
		self.received_calls = {}

		available_calls = self._build_call_options(discarder_id, discarded_tile)
		if available_calls:
			self.phase = 'call_wait'
			self.pending_calls = available_calls
			auto_result = self._auto_resolve_ai_ron_if_needed()
			if auto_result is not None:
				return auto_result
			return {
				'discarded_tile': discarded_tile,
				'discarder_id': discarder_id,
				'available_calls': available_calls,
				'awaiting_call': True,
				'current_turn': self.current_turn,
				'wall_count': len(self.wall),
				'is_game_over': self.is_game_over,
				'remaining_draws': max(len(self.wall), 0),
			}
		# available_callsがなければ次のプレイヤーがツモる

		drawn = self._advance_turn_after_no_call()
		ryukyoku_result = self._consume_ryukyoku_result()
		if ryukyoku_result is not None:
			return ryukyoku_result
		self.phase = 'discard'
		self.pending_calls = []
		self.last_discarded = None
		self.current_discarder_id = None
		auto_result = self._auto_discard_after_riichi_if_needed(drawn)

		# 暗槓可能な牌リストを返却
		available_ankan_tiles = []
		if self.current_turn == self.human_player_id and self.phase == 'discard':
			available_ankan_tiles = self.check_available_ankan(self.human_player_id)

		return {
			'discarded_tile': auto_result.get('discarded_tile', discarded_tile),
			'discarder_id': auto_result.get('discarder_id', discarder_id),
			'available_calls': auto_result.get('available_calls', []),
			'awaiting_call': auto_result.get('awaiting_call', False),
			'next_draw': auto_result.get('next_draw', drawn),
			'auto_log': auto_result.get('auto_log', []),
			'current_turn': self.current_turn,
			'wall_count': len(self.wall),
			'is_game_over': self.is_game_over,
			'remaining_draws': max(len(self.wall), 0),
			'available_ankan_tiles': available_ankan_tiles,
		}

	def resolve_pending_call(self, player_id: int, action: str, tiles: Optional[List[str]] = None) -> Dict[str, Any]:
		"""待機中の鳴き割り込みに対する入力を蓄積し、全員分揃ったら解決する"""
		tiles = tiles or []
		if self.is_game_over:
			return {'ok': False, 'error': 'Game is already over'}
		if self.phase != 'call_wait' or not self.pending_calls:
			return {'ok': False, 'error': 'No pending call'}

		entry = next((item for item in self.pending_calls if item['player_id'] == player_id), None)
		if entry is None:
			return {'ok': False, 'error': 'Player is not eligible for current call'}

		if getattr(self.players[player_id], 'is_riichi', False) and action not in ['ron', 'pass']:
			return {'ok': False, 'error': 'Riichi player can only choose ron or pass'}

		calls = entry.get('calls', {})
		valid_actions = {'pass'}
		if calls.get('can_ron'):
			valid_actions.add('ron')
		if calls.get('can_pong'):
			valid_actions.add('pong')
		if calls.get('can_kan'):
			valid_actions.add('kan')
		if calls.get('can_chow'):
			valid_actions.add('chow')

		if action not in valid_actions:
			return {'ok': False, 'error': f'Invalid action for player {player_id}: {action}'}

		if action == 'pass' and calls.get('can_ron', False):
			self.missed_ron_furiten[player_id] = True

		if action == 'chow':
			chow_combos = entry.get('chow_combos', [])
			if chow_combos and tiles and list(tiles) not in chow_combos:
				return {'ok': False, 'error': 'Invalid chow tiles'}

		# 返答を記録 (JSON互換のためplayer_idは文字列キーにする)
		self.received_calls[str(player_id)] = {'action': action, 'tiles': tiles}

		# 高優先度押下時の即時解決
		pending_by_id = {str(item['player_id']): item for item in self.pending_calls}
		unresolved_ids = [pid for pid in pending_by_id.keys() if pid not in self.received_calls]

		if action in ['pong', 'kan']:
			# 未回答のロン可能者がいなければ、チー/パスは無視して即解決。
			unresolved_ron_exists = any(
				pending_by_id[pid]['calls'].get('can_ron', False)
				for pid in unresolved_ids
			)
			if not unresolved_ron_exists:
				for pid in unresolved_ids:
					self.received_calls[pid] = {'action': 'pass', 'tiles': []}
				return self._execute_highest_priority_call()

		if action == 'chow':
			# 未回答のロン/ポン/カン可能者がいなければ即解決。
			unresolved_higher_exists = any(
				pending_by_id[pid]['calls'].get('can_ron', False)
				or pending_by_id[pid]['calls'].get('can_pong', False)
				or pending_by_id[pid]['calls'].get('can_kan', False)
				for pid in unresolved_ids
			)
			if not unresolved_higher_exists:
				for pid in unresolved_ids:
					self.received_calls[pid] = {'action': 'pass', 'tiles': []}
				return self._execute_highest_priority_call()

		# 鳴きの権利を持つ全員から返答が来たかチェック
		pending_player_ids = {str(item['player_id']) for item in self.pending_calls}
		if set(self.received_calls.keys()) != pending_player_ids:
			# まだ返答していないプレイヤーのUIだけを残すためのリスト作成
			remaining_calls = [c for c in self.pending_calls if str(c['player_id']) not in self.received_calls]
			return {
				'ok': True,
				'action': 'waiting',
				'awaiting_call': True,
				'available_calls': remaining_calls,
				'discarded_tile': self.last_discarded,
				'current_turn': self.current_turn,
			}

		# 全員の返答が揃ったため優先順位に従って実行
		return self._execute_highest_priority_call()

	def _execute_highest_priority_call(self) -> Dict[str, Any]:
		"""蓄積された返答から優先順位（ロン > ポン/カン > チー）を判定して実行する"""
		ron_calls = {pid: data for pid, data in self.received_calls.items() if data['action'] == 'ron'}
		pon_kan_calls = {pid: data for pid, data in self.received_calls.items() if data['action'] in ['pong', 'kan']}
		chow_calls = {pid: data for pid, data in self.received_calls.items() if data['action'] == 'chow'}

		action_taken = 'pass'
		response_data = {}

		if ron_calls:
			print("[DEBUG] _execute_highest_priority_call: RON called")
			requested_winner_ids = [int(pid) for pid in ron_calls.keys()]
			winner_ids = self._order_winners_from_discarder(requested_winner_ids)
			if not winner_ids:
				winner_ids = requested_winner_ids

			points_before = self._build_points_snapshot()
			winners: List[Dict[str, Any]] = []
			total_point_movements: List[Dict[str, int]] = []

			for winner_id in winner_ids:
				winner = self.players[winner_id]
				is_winner_riichi = bool(getattr(winner, 'is_riichi', False))
				value = self.estimate_agari_value(
					winner_id,
					self.last_discarded,
					is_tsumo=False,
					is_riichi=is_winner_riichi,
					is_ippatsu=self.ippatsu_eligible[winner_id],
				)
				if not value or not bool(value.get('valid')):
					continue

				point_movements = self._apply_agari_point_transfer(
					winner_id,
					value,
					is_tsumo=False,
					loser_id=self.current_discarder_id,
				)
				total_point_movements.extend(point_movements)

				winner_result: Dict[str, Any] = {
					'player_id': winner_id,
					'win_tile': self.last_discarded,
					'value': value,
					'point_movements': point_movements,
					'is_riichi': is_winner_riichi,
					'is_ippatsu': bool(self.ippatsu_eligible[winner_id] and is_winner_riichi),
				}
				if is_winner_riichi and len(self.dead_wall) >= 6:
					winner_result['ura_dora_indicator'] = self.dead_wall[5]
				winners.append(winner_result)

			if not winners:
				drawn = self._advance_turn_after_no_call()
				auto_result = self._auto_discard_after_riichi_if_needed(drawn)
				response_data = {
					'ok': True, 'action': 'pass',
					'awaiting_call': auto_result.get('awaiting_call', False),
					'available_calls': auto_result.get('available_calls', []),
					'discarded_tile': auto_result.get('discarded_tile'),
					'discarder_id': auto_result.get('discarder_id'),
					'next_draw': auto_result.get('next_draw', drawn),
					'auto_log': auto_result.get('auto_log', []),
					'current_turn': self.current_turn,
					'is_game_over': self.is_game_over,
					'wall_count': len(self.wall),
					'remaining_draws': max(len(self.wall), 0),
				}
			else:
				kyotaku_receiver = winners[0]['player_id']
				kyotaku_movement = self._apply_kyotaku_to_winner(kyotaku_receiver)
				if kyotaku_movement is not None:
					total_point_movements.append(kyotaku_movement)
					winners[0]['point_movements'] = winners[0]['point_movements'] + [kyotaku_movement]

				winner_ids = [winner['player_id'] for winner in winners]
				winner_was_dealer = any(winner_id == self.dealer_id for winner_id in winner_ids)
				dealer_before = self.dealer_id
				honba_before = self.honba
				self._apply_agari_round_progression_for_winners(winner_ids)

				representative = winners[0]
				response_data = {
					'ok': True,
					'action': 'ron',
					'agari': True,
					'type': 'ron',
					'player_id': representative['player_id'],
					'win_tile': representative['win_tile'],
					'value': representative['value'],
					'point_movements': representative['point_movements'],
					'ura_dora_indicator': representative.get('ura_dora_indicator'),
					'winners': winners,
					'round_result': {
						'discarder_id': self.current_discarder_id,
						'kyotaku_receiver': kyotaku_receiver,
						'total_point_movements': total_point_movements,
						'dealer_before': dealer_before,
						'dealer_after': self.dealer_id,
						'honba_before': honba_before,
						'honba_after': self.honba,
					},
					'points_before': points_before,
					'points_after': self._build_points_snapshot(),
					'kyotaku_riichi': self.kyotaku_riichi,
				}

				if self._should_end_game_after_agari(representative['player_id'], winner_was_dealer):
					response_data['is_game_over'] = True
					response_data['final_settlement'] = self._finalize_game()
				else:
					self.start_game()
					response_data['new_hand_started'] = True
		elif pon_kan_calls:
			self.ippatsu_eligible = [False] * self.num_players
			pid = int(list(pon_kan_calls.keys())[0])
			data = pon_kan_calls[str(pid)]
			if data['action'] == 'pong':
				self.apply_pong(pid, [self.last_discarded, self.last_discarded, self.last_discarded])
			else:
				self.apply_kan(pid, self.last_discarded, is_closed=False)
			action_taken = data['action']
		elif chow_calls:
			self.ippatsu_eligible = [False] * self.num_players
			pid = int(list(chow_calls.keys())[0])
			data = chow_calls[str(pid)]
			tiles = data['tiles'] if data['tiles'] else self.find_chow_combinations(pid, self.last_discarded)[0]
			self.apply_chow(pid, tiles)
			action_taken = 'chow'
		else:
			drawn = self._advance_turn_after_no_call()
			ryukyoku_result = self._consume_ryukyoku_result()
			if ryukyoku_result is not None:
				response_data = ryukyoku_result
				action_taken = 'ryukyoku'
			else:
				auto_result = self._auto_discard_after_riichi_if_needed(drawn)
				action_taken = 'pass'
				response_data = {
					'ok': True, 'action': 'pass',
					'awaiting_call': auto_result.get('awaiting_call', False),
					'available_calls': auto_result.get('available_calls', []),
					'discarded_tile': auto_result.get('discarded_tile'),
					'discarder_id': auto_result.get('discarder_id'),
					'next_draw': auto_result.get('next_draw', drawn),
					'auto_log': auto_result.get('auto_log', []),
					'current_turn': self.current_turn, 'is_game_over': self.is_game_over,
					'wall_count': len(self.wall), 'remaining_draws': max(len(self.wall), 0),
				}

		is_awaiting_new_call = bool(response_data.get('awaiting_call', False))
		if not is_awaiting_new_call:
			self.phase = 'discard'
			self.pending_calls = []
			self.last_discarded = None
			self.current_discarder_id = None
		self.received_calls = {}

		if not response_data:
			response_data = {
				'ok': True, 'action': action_taken, 'awaiting_call': False, 'available_calls': [],
				'current_turn': self.current_turn, 'is_game_over': self.is_game_over,
				'wall_count': len(self.wall), 'remaining_draws': max(len(self.wall), 0),
			}

		return response_data

	def to_dict(self) -> Dict[str, Any]:
		"""ゲーム状態を辞書化"""
		return {
			'current_turn': self.current_turn,
			'is_game_over': self.is_game_over,
			'wall_count': len(self.wall),
			'kyotaku_riichi': self.kyotaku_riichi,
			'final_settlement': self.final_settlement,
			'players': [p.to_dict() for p in self.players],
		}

	def to_json_serializable(self) -> Dict[str, Any]:
		"""JSON化できる辞書形式で返す(Flaskで使用)"""
		return {
			'current_turn': self.current_turn,
			'is_game_over': self.is_game_over,
			'phase': self.phase,
			'dealer_id': self.dealer_id,
			'honba': self.honba,
			'kyotaku_riichi': self.kyotaku_riichi,
			'kan_count': self.kan_count,
			'seat_winds': self.get_seat_winds(),
			'last_discarded': self.last_discarded,
			'pending_calls': self.pending_calls,
			'passed_callers': self.passed_callers,
			'current_discarder_id': self.current_discarder_id,
			'wall': self.wall,
			'wall_count': len(self.wall),
			'dora_indicator': self.dora_indicator,
			'ura_dora_indicator': getattr(self, 'ura_dora_indicator', None),
			'dead_wall': self.dead_wall,
			'round_wind': self.round_wind,
			'dealer_experience': self.dealer_experience,
			'end_game_config': self._get_end_game_config(),
			'final_settlement': self.final_settlement,
			'points': self._build_points_snapshot(),
			'players': [
				{
					'player_id': p.player_id,
					'points': p.points,
					'hand': p.hand.to_list(),
					'shanten': p.get_shanten(),
					'discards': p.discards,
					'melds': p.melds,
					'is_ai': p.is_ai,
					'is_riichi': getattr(p, 'is_riichi', False),
					'is_menzen': getattr(p, 'is_menzen', len(p.melds) == 0)
				}
				for p in self.players
			],
			'ippatsu_eligible': self.ippatsu_eligible,
			'riichi_locked_hands': self.riichi_locked_hands,
			'riichi_wait_tiles': self.riichi_wait_tiles,
			'same_turn_furiten': self.same_turn_furiten,
			'missed_ron_furiten': self.missed_ron_furiten,
			'received_calls': self.received_calls,
			'available_ankan_tiles': self.check_available_ankan(self.human_player_id) if self.current_turn == self.human_player_id and self.phase == 'discard' else [],
		}

	def check_agari(self, player_id: int) -> bool:
		"""
		指定プレイヤーがアガり形かどうかを判定
		
		Args:
			player_id: プレイヤーID
		
		Returns:
			アガり形なら True
		"""
		if player_id < 0 or player_id >= len(self.players):
			return False
		
		player = self.players[player_id]
		hand_tiles = player.hand.to_list()
		if not hand_tiles:
			return False
		melds = self._agari_checker.meld_strings_to_objects(player.melds)
		player_wind = self.get_player_wind(player_id)

		# 14枚状態では1枚を和了牌として抜き、13枚+和了牌として評価する。
		for idx, win_tile in enumerate(hand_tiles):
			reduced = list(hand_tiles)
			reduced.pop(idx)
			if self._agari_checker.can_win(
				hand_tiles=reduced,
				win_tile=win_tile,
				melds=melds,
				is_tsumo=True,
				player_wind=player_wind,
				round_wind=self.round_wind,
			):
				return True
		return False

	def estimate_agari_value(
		self,
		player_id: int,
		win_tile: str,
		is_tsumo: bool = True,
		is_riichi: bool = False,
		is_ippatsu: Optional[bool] = None,
	) -> Dict[str, Any]:
		"""
		プレイヤーのアガり成功時の手数を計算
		
		Args:
			player_id: プレイヤーID
			win_tile: アガり牌
			is_tsumo: ツモ和了かどうか
		
		Returns:
			手数計算結果(is_winning の詳細）
		"""
		if player_id < 0 or player_id >= len(self.players):
			return {
				'valid': False,
				'error': 'プレイヤーIDが無効です',
				'han': 0,
				'fu': 0,
				'cost': {'main': 0},
				'limit': 'なし',
				'yaku': [],
			}
		
		player = self.players[player_id]
		is_dealer = (player_id == self.dealer_id)
		melds = self._agari_checker.meld_strings_to_objects(player.melds)
		
		# 自風を計算（現在の親を東として算出）
		player_wind = self.get_player_wind(player_id)
		
		# ドラ表示牌・裏ドラ表示牌をリストに変換（カン分のドラ増加を含む）
		dora_indicators = self._get_revealed_dora_indicators()
		ura_dora = None
		if is_riichi and self.dead_wall:
			for i in range(1 + max(self.kan_count, 0)):
				idx = 5 + 2 * i
				if idx < len(self.dead_wall):
					ura_dora = self.dead_wall[idx]
					dora_indicators.append(self.dead_wall[idx])
		if not dora_indicators:
			dora_indicators = None
		effective_is_ippatsu = bool(
			(self.ippatsu_eligible[player_id] if is_ippatsu is None else is_ippatsu)
			and is_riichi
		)
		return player.hand.estimate_win_value(
			win_tile, is_tsumo, is_dealer,
			melds=melds,
			player_wind=player_wind, round_wind=self.round_wind,
			dora_indicators=dora_indicators,
			is_riichi=is_riichi,
			is_ippatsu=effective_is_ippatsu,
			honba_count=self.honba,
		)

	def check_and_calculate_win(
		self, player_id: int, win_tile: str, is_tsumo: bool = True, is_riichi: bool = False
	) -> Dict[str, Any]:
		"""
		プレイヤーのアガりをチェックして点数を計算
        
		Args:
			player_id: プレイヤーID
			win_tile: アガり牌
			is_tsumo: ツモ和了かどうか
        
		Returns:
			{
				'agari': bool,
				'value': Dict,
				'ura_dora_indicator': str | None
			}
		"""
		is_agari = self.check_agari(player_id)
		player = self.players[player_id]
		actual_is_riichi = getattr(player, 'is_riichi', False) or is_riichi
		points_before = self._build_points_snapshot()
		value = self.estimate_agari_value(
			player_id,
			win_tile,
			is_tsumo,
			actual_is_riichi,
			self.ippatsu_eligible[player_id],
		) if is_agari else None
		point_movements: List[Dict[str, int]] = []
		if is_agari and value:
			point_movements = self._apply_agari_point_transfer(
				player_id,
				value,
				is_tsumo=is_tsumo,
				loser_id=self.current_discarder_id,
			)
			kyotaku_movement = self._apply_kyotaku_to_winner(player_id)
			if kyotaku_movement is not None:
				point_movements.append(kyotaku_movement)
		result = {
			'agari': is_agari,
			'player_id': player_id,
			'win_tile': win_tile,
			'value': value,
			'point_movements': point_movements,
			'points_before': points_before,
			'points_after': self._build_points_snapshot(),
			'kyotaku_riichi': self.kyotaku_riichi,
		}
		ura_dora_indicator = None
		if is_agari and actual_is_riichi:
			ura_dora_indicator = self.dead_wall[5] if len(self.dead_wall) >= 6 else None
		if is_agari:
			winner_was_dealer = (player_id == self.dealer_id)
			self._apply_agari_round_progression(player_id)
			if self._should_end_game_after_agari(player_id, winner_was_dealer):
				result['is_game_over'] = True
				result['final_settlement'] = self._finalize_game()
			else:
				self.start_game()
				result['new_hand_started'] = True
		if ura_dora_indicator is not None:
			result['ura_dora_indicator'] = ura_dora_indicator
		return result

	def check_available_calls(self, player_id: int, discarded_tile: str) -> Dict[str, bool]:
		"""
		プレイヤーが実行可能な鳴きをチェック
		
		Args:
			player_id: プレイヤーID
			discarded_tile: 捨てられた牌
		
		Returns:
			{
				'can_pong': bool,
				'can_chow': bool,
				'can_ron': bool,
			}
		"""
		if player_id < 0 or player_id >= len(self.players):
			return {'can_pong': False, 'can_chow': False, 'can_ron': False}
		
		player = self.players[player_id]
		hand_tiles = player.hand.to_list()
		ron_info = self._can_ron_with_value(player_id, discarded_tile)
		
		# チーが可能な場合は番のプレイヤーチェック（捨てたプレイヤーの ディーラー番の次 までが可能）
		can_chow = False
		
		# ロン判定
		can_ron = bool(ron_info.get('can_ron'))

		if getattr(player, 'is_riichi', False):
			return {
				'can_pong': False,
				'can_chow': False,
				'can_ron': can_ron,
			}
		
		return {
			'can_pong': self._call_checker.can_pong(hand_tiles, discarded_tile),
			'can_chow': self._call_checker.can_chow(hand_tiles, discarded_tile),
			'can_ron': can_ron,
		}

	def apply_kan(self, player_id: int, tile: str, is_closed: bool = False) -> bool:
		"""
		プレイヤーがカンを実行する。明槓（捨て牌利用）は is_closed=False。

		Args:
			player_id: プレイヤーID
			tile: カンに使う牌（文字列）
			is_closed: 暗槓か

		Returns:
			成功なら True
		"""
		if player_id < 0 or player_id >= len(self.players):
			return False

		player = self.players[player_id]
		if getattr(player, 'is_riichi', False):
			return False

		# 明槓の場合は最後の捨て牌が対象であるべき
		if not is_closed and self.last_discarded != tile:
			return False
		ok = player.call_kan(tile, is_closed=is_closed)
		if ok:
			self.ippatsu_eligible = [False] * self.num_players
			self.kan_count += 1
			next_dora_idx = 4 + 2 * self.kan_count
			if self.dead_wall and next_dora_idx < len(self.dead_wall):
				self.dora_indicator = self.dead_wall[next_dora_idx]
			# 明槓なら捨て牌は場から消費済み（last_discarded をクリア）
			if not is_closed:
				self.last_discarded = None
			# カンをしたプレイヤーに番が移る
			self.current_turn = player_id
			# 補充牌を1枚ツモさせる（山があれば）
			if self.wall:
				repl = self.wall.pop()
				player.add_tile(repl)
				# 補充牌は process_discard の auto_log で追記される
		return ok

	def find_pong_combinations(self, player_id: int, discarded_tile: str) -> List[List[str]]:
		"""
		ポンの組み合わせを検出

		Args:
			player_id: プレイヤーID
			discarded_tile: 捨てられた牌

		Returns:
			ポンの組み合わせリスト（通常は1つ）
		"""
		if player_id < 0 or player_id >= len(self.players):
			return []
		
		player = self.players[player_id]
		
		if not self._call_checker.can_pong(player.hand.to_list(), discarded_tile):
			return []
		
		# ポンは常に1つの組み合わせのみ
		return [[discarded_tile, discarded_tile, discarded_tile]]

	def find_chow_combinations(self, player_id: int, discarded_tile: str) -> List[List[str]]:
		"""
		チーの可能な組み合わせを検出
		
		Args:
			player_id: プレイヤーID
			discarded_tile: 捨てられた牌
		
		Returns:
			チーの組み合わせリスト
		"""
		if player_id < 0 or player_id >= len(self.players):
			return []
		
		player = self.players[player_id]
		hand_tiles = player.hand.to_list()
		
		possible = CallChecker._find_possible_chows(hand_tiles, discarded_tile)
		return [list(combo) for combo in possible]

	def apply_pong(self, player_id: int, tiles: List[str]) -> bool:
		"""
		ポンを適用
		
		Args:
			player_id: プレイヤーID
			tiles: ポンを作る3つの牌
		
		Returns:
			成功なら True
		"""
		if player_id < 0 or player_id >= len(self.players):
			return False
		if getattr(self.players[player_id], 'is_riichi', False):
			return False

		ok = self.players[player_id].call_pong(tiles)
		if ok:
			self.ippatsu_eligible = [False] * self.num_players
			self.current_turn = player_id
			self.last_discarded = None
		return ok

	def apply_chow(self, player_id: int, tiles: List[str]) -> bool:
		"""
		チーを適用
		
		Args:
			player_id: プレイヤーID
			tiles: チーを作る3つの牌
		
		Returns:
			成功なら True
		"""
		if player_id < 0 or player_id >= len(self.players):
			return False
		if getattr(self.players[player_id], 'is_riichi', False):
			return False
		if self.last_discarded is None:
			return False

		ok = self.players[player_id].call_chow(tiles, discarded_tile=self.last_discarded)
		if ok:
			self.ippatsu_eligible = [False] * self.num_players
			self.current_turn = player_id
			self.last_discarded = None
		return ok

	def check_ron(self, player_id: int, discarded_tile: str) -> Dict[str, Any]:
		"""
		ロン和了をチェックして点数を計算

		Args:
			player_id: プレイヤーID
			discarded_tile: ロンする牌

		Returns:
			{
				'can_ron': bool,
				'value': Dict (ロンが可能な場合),
			}
		"""
		ron_info = self._can_ron_with_value(player_id, discarded_tile)
		if not ron_info['can_ron']:
			return {'can_ron': False, 'value': ron_info.get('value')}

		return {
			'can_ron': True,
			'player_id': player_id,
			'discarded_tile': discarded_tile,
			'value': ron_info['value'],
		}

	def is_furiten(self, player_id: int) -> bool:
		"""総合フリテン判定（捨て牌/同巡内/見逃し）。"""
		if player_id < 0 or player_id >= len(self.players):
			return False
		return bool(
			self._is_discard_furiten(player_id)
			or self.same_turn_furiten[player_id]
			or self.missed_ron_furiten[player_id]
		)

	def get_agari_tiles(self, player_id: int) -> List[str]:
		"""指定プレイヤーの待ち牌(アガリ牌)一覧を返す。"""
		if player_id < 0 or player_id >= len(self.players):
			return []

		player = self.players[player_id]
		hand_tiles = player.hand.to_list()
		melds = player.melds

		# 副露分を除いた暗部の期待枚数（14 - 副露枚数）
		meld_tiles_count = self._effective_meld_tiles_count(melds)
		expected_concealed = 14 - meld_tiles_count

		all_tiles = ['1m','2m','3m','4m','5m','6m','7m','8m','9m',
					 '1p','2p','3p','4p','5p','6p','7p','8p','9p',
					 '1s','2s','3s','4s','5s','6s','7s','8s','9s',
					 'E','S','W','N','P','F','C']

		# 暗部が13枚（1枚待ち）の通常ケース
		if len(hand_tiles) == expected_concealed - 1:
			winners: List[str] = []
			for candidate in all_tiles:
				trial = hand_tiles + [candidate]
				if self._agari_checker.is_agari(trial, melds=melds):
					winners.append(candidate)
			return winners

		# 暗部が14枚のときは、1枚切った後に成立する待ち牌を合算して返す
		if len(hand_tiles) == expected_concealed:
			winners_set = set()
			for i in range(len(hand_tiles)):
				reduced = list(hand_tiles)
				reduced.pop(i)
				for candidate in all_tiles:
					trial = reduced + [candidate]
					if self._agari_checker.is_agari(trial, melds=melds):
						winners_set.add(candidate)
			return [tile for tile in all_tiles if tile in winners_set]

		return []
