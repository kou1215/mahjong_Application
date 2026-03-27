"""Round/wind and dora related operations for Game."""

from typing import Any, List

from mahjong.constants import EAST, SOUTH, WEST, NORTH


class RoundStateManager:
    """Manages round progress, seat winds, and dora visibility."""

    def __init__(self, game: Any):
        self.game = game

    def get_revealed_dora_indicators(self) -> List[str]:
        if not self.game.dead_wall:
            # Compatibility path: older/incomplete session data may only have dora_indicator.
            return [self.game.dora_indicator] if self.game.dora_indicator else []

        indicators: List[str] = []
        max_revealed = 1 + max(self.game.kan_count, 0)
        for i in range(max_revealed):
            idx = 4 + 2 * i
            if idx < len(self.game.dead_wall):
                indicators.append(self.game.dead_wall[idx])
        return indicators

    def get_player_wind(self, player_id: int) -> int:
        winds = [EAST, SOUTH, WEST, NORTH]
        return winds[(player_id - self.game.dealer_id) % len(winds)]

    def get_seat_winds(self) -> List[int]:
        return [self.get_player_wind(pid) for pid in range(self.game.num_players)]

    def advance_round_wind(self) -> None:
        if self.game.round_wind == EAST:
            self.game.round_wind = SOUTH
        elif self.game.round_wind == SOUTH:
            self.game.round_wind = WEST
        elif self.game.round_wind == WEST:
            self.game.round_wind = NORTH
