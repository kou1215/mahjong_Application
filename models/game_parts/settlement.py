"""Point transfer and end-game settlement operations for Game."""

from typing import Any, Dict, List, Optional

from mahjong.constants import EAST, SOUTH


class SettlementManager:
    """Handles point movements, progression after win, and game finalization."""

    def __init__(self, game: Any):
        self.game = game

    def get_end_game_config(self) -> Dict[str, bool]:
        return dict(self.game.end_game_config)

    def mark_dealer_experience(self, dealer_id: int) -> None:
        if 0 <= dealer_id < self.game.num_players:
            self.game.dealer_experience[dealer_id] = True

    def _handle_round_wind_wrap(self) -> None:
        previous_wind = self.game.round_wind
        if previous_wind == SOUTH:
            # 半荘は南場終了で打ち切るため、西場へは進めない。
            return

        self.game._round_state.advance_round_wind()
        if previous_wind == EAST and self.game.round_wind == SOUTH:
            # 南場突入時点から親経験を数え直す。
            self.game.dealer_experience = [False] * self.game.num_players
            self.mark_dealer_experience(self.game.dealer_id)

    def _is_south_round_completed(self) -> bool:
        return self.game.round_wind == SOUTH and all(self.game.dealer_experience)

    def should_end_game_after_agari(self, winner_was_dealer: bool) -> bool:
        cfg = self.game.end_game_config or {}

        if cfg.get("end_on_negative_points", True) and any(p.points < 0 for p in self.game.players):
            return True

        if cfg.get("require_all_dealers_experienced", True) and not self._is_south_round_completed():
            return False

        if cfg.get("require_all_non_negative_points", True):
            if any(p.points < 0 for p in self.game.players):
                return False

        return True

    def should_end_game_after_ryukyoku(self) -> bool:
        cfg = self.game.end_game_config or {}

        if cfg.get("end_on_negative_points", True) and any(p.points < 0 for p in self.game.players):
            return True

        if cfg.get("require_all_dealers_experienced", True) and not self._is_south_round_completed():
            return False

        if cfg.get("require_all_non_negative_points", True):
            if any(p.points < 0 for p in self.game.players):
                return False

        return True

    def build_points_snapshot(self) -> List[int]:
        return [p.points for p in self.game.players]

    def build_final_settlement(self) -> Dict[str, Any]:
        sorted_players = sorted(self.game.players, key=lambda p: (-p.points, p.player_id))
        ranking: List[Dict[str, int]] = []
        for rank, p in enumerate(sorted_players, start=1):
            ranking.append(
                {
                    "rank": rank,
                    "player_id": p.player_id,
                    "points": p.points,
                    "delta": p.points - 25000,
                }
            )

        return {
            "final_points": self.build_points_snapshot(),
            "ranking": ranking,
            "kyotaku_riichi": self.game.kyotaku_riichi,
        }

    def finalize_game(self) -> Dict[str, Any]:
        self.game.is_game_over = True
        self.game.final_settlement = self.build_final_settlement()
        return self.game.final_settlement

    def apply_agari_round_progression(self, winner_id: int) -> None:
        if winner_id == self.game.dealer_id:
            self.game.honba += 1
            self.mark_dealer_experience(self.game.dealer_id)
            return

        self.game.honba = 0
        old_dealer = self.game.dealer_id
        self.game.dealer_id = (self.game.dealer_id + 1) % self.game.num_players
        self.mark_dealer_experience(self.game.dealer_id)
        if old_dealer == self.game.num_players - 1 and self.game.dealer_id == 0:
            self._handle_round_wind_wrap()

    def apply_agari_round_progression_for_winners(self, winner_ids: List[int]) -> None:
        winner_set = set(winner_ids)
        if self.game.dealer_id in winner_set:
            self.game.honba += 1
            self.mark_dealer_experience(self.game.dealer_id)
            return

        self.game.honba = 0
        old_dealer = self.game.dealer_id
        self.game.dealer_id = (self.game.dealer_id + 1) % self.game.num_players
        self.mark_dealer_experience(self.game.dealer_id)
        if old_dealer == self.game.num_players - 1 and self.game.dealer_id == 0:
            self._handle_round_wind_wrap()

    def apply_ryukyoku_round_progression(self, tenpai_players: List[int]) -> None:
        dealer_in_tenpai = self.game.dealer_id in set(tenpai_players)

        if dealer_in_tenpai:
            self.game.honba += 1
            self.mark_dealer_experience(self.game.dealer_id)
            return

        self.game.honba = 0
        old_dealer = self.game.dealer_id
        self.game.dealer_id = (self.game.dealer_id + 1) % self.game.num_players
        self.mark_dealer_experience(self.game.dealer_id)
        if old_dealer == self.game.num_players - 1 and self.game.dealer_id == 0:
            self._handle_round_wind_wrap()

    def apply_ryukyoku_tenpai_payments(self, tenpai_players: List[int]) -> List[Dict[str, int]]:
        tenpai_set = set(tenpai_players)
        if not tenpai_set or len(tenpai_set) == self.game.num_players:
            return []

        noten_players = [pid for pid in range(self.game.num_players) if pid not in tenpai_set]
        if not noten_players:
            return []

        total_payment = 3000
        payment_per_noten = total_payment // len(noten_players)
        gain_per_tenpai = total_payment // len(tenpai_set)

        movements: List[Dict[str, int]] = []
        for pid in noten_players:
            self.game.players[pid].points -= payment_per_noten

        for pid in tenpai_set:
            self.game.players[pid].points += gain_per_tenpai

        tenpai_order = sorted(tenpai_set)
        num_tenpai = len(tenpai_order)

        for from_pid in noten_players:
            # Evenly split this noten player's payment across all tenpai players.
            base_share = payment_per_noten // num_tenpai
            remainder = payment_per_noten % num_tenpai
            for idx, to_pid in enumerate(tenpai_order):
                share = base_share + (1 if idx < remainder else 0)
                if share <= 0:
                    continue
                movements.append({"from": from_pid, "to": to_pid, "amount": share})

        return movements

    def apply_riichi_deposit(self, player_id: int) -> bool:
        if player_id < 0 or player_id >= self.game.num_players:
            return False
        player = self.game.players[player_id]
        if player.points < 1000:
            return False
        player.points -= 1000
        self.game.kyotaku_riichi += 1
        return True

    def apply_kyotaku_to_winner(self, winner_id: int) -> Optional[Dict[str, int]]:
        if self.game.kyotaku_riichi <= 0:
            return None
        amount = self.game.kyotaku_riichi * 1000
        self.game.players[winner_id].points += amount
        self.game.kyotaku_riichi = 0
        return {"from": -1, "to": winner_id, "amount": amount}

    def apply_agari_point_transfer(
        self,
        winner_id: int,
        value: Dict[str, Any],
        is_tsumo: bool,
        loser_id: Optional[int] = None,
    ) -> List[Dict[str, int]]:
        if winner_id < 0 or winner_id >= self.game.num_players:
            return []

        cost = (value or {}).get("cost", {}) if value else {}
        movements: List[Dict[str, int]] = []

        if is_tsumo:
            main = int(cost.get("main", 0)) + int(cost.get("main_bonus", 0))
            additional = int(cost.get("additional", 0)) + int(cost.get("additional_bonus", 0))
            if main <= 0 and additional <= 0:
                return []

            total_gain = 0
            is_winner_dealer = winner_id == self.game.dealer_id
            for pid in range(self.game.num_players):
                if pid == winner_id:
                    continue
                payment = main if (is_winner_dealer or pid == self.game.dealer_id) else additional
                if payment <= 0:
                    continue
                self.game.players[pid].points -= payment
                total_gain += payment
                movements.append({"from": pid, "to": winner_id, "amount": payment})

            if total_gain > 0:
                self.game.players[winner_id].points += total_gain
            return movements

        total = int(cost.get("total", cost.get("main", 0)))
        if total <= 0:
            return []

        target_loser = loser_id
        if target_loser is None:
            target_loser = self.game.current_discarder_id
        if (
            target_loser is None
            or target_loser < 0
            or target_loser >= self.game.num_players
            or target_loser == winner_id
        ):
            return []

        self.game.players[target_loser].points -= total
        self.game.players[winner_id].points += total
        movements.append({"from": target_loser, "to": winner_id, "amount": total})
        return movements
