"""Response builders for web routes."""

import os

from mahjong.constants import EAST, SOUTH, WEST, NORTH

from models.game import Game

WEB_DEBUG_LOG = os.environ.get("MAHJONG_WEB_DEBUG", "0") == "1"


def debug_log(message: str) -> None:
    if WEB_DEBUG_LOG:
        print(message)


def wind_to_label(wind: int) -> str:
    """Convert wind constants to Japanese labels."""
    if wind == EAST:
        return "東"
    if wind == SOUTH:
        return "南"
    if wind == WEST:
        return "西"
    if wind == NORTH:
        return "北"
    return str(wind)


def build_state_response(game: Game, result: dict | None = None) -> dict:
    """Build a JSON-friendly state payload for frontend."""
    result = result or {}
    player0 = game.players[0]
    is_my_turn = game.current_turn == 0
    is_discard_phase = game.phase == "discard"
    is_not_riichi = not getattr(player0, "is_riichi", False)
    is_menzen = getattr(player0, "is_menzen", len(player0.melds) == 0)
    is_tenpai = player0.get_shanten() <= 0

    can_riichi = is_my_turn and is_discard_phase and is_not_riichi and is_menzen and is_tenpai
    debug_log(
        "[DEBUG Riichi] "
        f"turn:{is_my_turn}, phase:{is_discard_phase}, not_riichi:{is_not_riichi}, "
        f"menzen:{is_menzen}, tenpai:{is_tenpai} -> can_riichi:{can_riichi}"
    )
    response_data = {
        "current_turn": game.current_turn,
        "phase": game.phase,
        "points": [p.points for p in game.players],
        "round_wind": game.round_wind,
        "round_wind_label": wind_to_label(game.round_wind),
        "dealer_id": game.dealer_id,
        "honba": game.honba,
        "kyotaku_riichi": game.kyotaku_riichi,
        "seat_winds": game.get_seat_winds(),
        "seat_wind_labels": [wind_to_label(w) for w in game.get_seat_winds()],
        "awaiting_call": result.get("awaiting_call", game.phase == "call_wait"),
        "discarded_tile": result.get("discarded_tile", game.last_discarded),
        "discarder_id": result.get("discarder_id", game.current_discarder_id),
        "available_calls": result.get("available_calls", game.pending_calls),
        "next_draw": result.get("next_draw"),
        "player0_draw": result.get("player0_draw"),
        "auto_log": result.get("auto_log", []),
        "wall_count": result.get("wall_count", len(game.wall)),
        "is_game_over": result.get("is_game_over", game.is_game_over),
        "hands": [p.hand.to_list() for p in game.players],
        "discards": [p.discards for p in game.players],
        "shanten_list": [p.get_shanten() for p in game.players],
        "dora_indicator": game.dora_indicator,
        "dora_indicators": game.get_revealed_dora_indicators(),
        "remaining_draws": result.get("remaining_draws", max(0, len(game.wall))),
        "melds": [p.melds for p in game.players],
        "agari_tiles": [game.get_agari_tiles(i) for i in range(game.num_players)],
        "can_riichi": can_riichi,
        "is_riichi": [p.is_riichi for p in game.players],
        "ippatsu_eligible": game.ippatsu_eligible,
        "furiten_list": [game.is_furiten(i) for i in range(game.num_players)],
        "same_turn_furiten": game.same_turn_furiten,
        "missed_ron_furiten": game.missed_ron_furiten,
        "available_ankan_tiles": game.check_available_ankan(0),
        "can_tsumo_agari": game.check_agari(0),
    }
    if "ok" in result:
        response_data["ok"] = result["ok"]
    if "action" in result:
        response_data["action"] = result["action"]
    if "error" in result:
        response_data["error"] = result["error"]
    if "agari" in result:
        response_data["agari"] = result["agari"]
    if "type" in result:
        response_data["type"] = result["type"]
    if "player_id" in result:
        response_data["player_id"] = result["player_id"]
    if "win_tile" in result:
        response_data["win_tile"] = result["win_tile"]
    if "value" in result:
        response_data["value"] = result["value"]
    if "ura_dora_indicator" in result:
        response_data["ura_dora_indicator"] = result["ura_dora_indicator"]
    if "new_hand_started" in result:
        response_data["new_hand_started"] = result["new_hand_started"]
    if "point_movements" in result:
        response_data["point_movements"] = result["point_movements"]
    if "winners" in result:
        response_data["winners"] = result["winners"]
    if "round_result" in result:
        response_data["round_result"] = result["round_result"]
    if "points_before" in result:
        response_data["points_before"] = result["points_before"]
    if "points_after" in result:
        response_data["points_after"] = result["points_after"]
    if "final_settlement" in result:
        response_data["final_settlement"] = result["final_settlement"]
    if "kyotaku_riichi" in result:
        response_data["kyotaku_riichi"] = result["kyotaku_riichi"]
    return response_data
