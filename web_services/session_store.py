"""Session persistence for web game state."""

from flask import session

from models.game import Game
from mahjong.constants import EAST


def get_game_from_session() -> Game:
    """Restore game state from Flask session."""
    game_data = session.get("game_data")
    if game_data is None:
        game = Game(num_players=4, human_player_id=0)
        game.start_game()
        save_game_to_session(game)
        return game

    # Backward compatibility for old session schema.
    # If core dora/dead-wall keys are missing, rebuild a fresh hand to avoid broken UI state.
    required_keys = {"dead_wall", "dora_indicator", "kan_count", "round_wind"}
    if not required_keys.issubset(set(game_data.keys())):
        game = Game(num_players=4, human_player_id=0)
        game.start_game()
        save_game_to_session(game)
        return game

    game = Game(num_players=4, human_player_id=0)
    game.current_turn = game_data.get("current_turn", 0)
    game.is_game_over = game_data.get("is_game_over", False)
    game.wall = game_data.get("wall", [])
    game.dora_indicator = game_data.get("dora_indicator")
    game.dead_wall = game_data.get("dead_wall", [])
    game.ura_dora_indicator = game_data.get("ura_dora_indicator")
    game.round_wind = game_data.get("round_wind", EAST)
    game.dealer_id = game_data.get("dealer_id", 0)
    game.honba = game_data.get("honba", 0)
    game.kyotaku_riichi = game_data.get("kyotaku_riichi", 0)
    game.kan_count = game_data.get("kan_count", 0)
    game.phase = game_data.get("phase", "discard")
    game.last_discarded = game_data.get("last_discarded")
    game.pending_calls = game_data.get("pending_calls", [])
    game.passed_callers = game_data.get("passed_callers", [])
    game.current_discarder_id = game_data.get("current_discarder_id")

    players_data = game_data.get("players", [])
    for i, p_data in enumerate(players_data):
        game.players[i].points = p_data.get("points", game.players[i].points)
        game.players[i].hand.tiles = p_data.get("hand", [])
        game.players[i].discards = p_data.get("discards", [])
        game.players[i].melds = p_data.get("melds", [])
        game.players[i].is_riichi = p_data.get("is_riichi", False)

    game.received_calls = game_data.get("received_calls", {})
    game.ippatsu_eligible = game_data.get("ippatsu_eligible", [False] * game.num_players)
    game.riichi_locked_hands = game_data.get("riichi_locked_hands", [None] * game.num_players)
    game.riichi_wait_tiles = game_data.get("riichi_wait_tiles", [[] for _ in range(game.num_players)])
    game.same_turn_furiten = game_data.get("same_turn_furiten", [False] * game.num_players)
    game.missed_ron_furiten = game_data.get("missed_ron_furiten", [False] * game.num_players)
    game.dealer_experience = game_data.get("dealer_experience", [False] * game.num_players)
    if not any(game.dealer_experience) and 0 <= game.dealer_id < game.num_players:
        game.dealer_experience[game.dealer_id] = True
    game.end_game_config = game_data.get("end_game_config", game._get_end_game_config())
    game.final_settlement = game_data.get("final_settlement")

    # Fallback: if dead wall exists but dora_indicator is missing, recover from the standard index.
    if game.dora_indicator is None and len(game.dead_wall) >= 5:
        game.dora_indicator = game.dead_wall[4]

    return game


def save_game_to_session(game: Game) -> None:
    """Persist current game state into Flask session."""
    session["game_data"] = game.to_json_serializable()
