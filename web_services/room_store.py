"""Room-scoped in-memory store for multiplayer Step1."""

from __future__ import annotations

import random
import string
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from itsdangerous import BadSignature, URLSafeSerializer

from models.game import Game
from models.player import AIPlayer, Player
from web_services.response_builder import build_state_response


ROOM_ID_ALPHABET = string.ascii_uppercase + string.digits
ROOM_ID_LENGTH = 6
ROOM_ID_MAX_RETRY = 20
RECONNECT_GRACE_SECONDS = 300


class RoomStoreError(Exception):
    """Domain-level room store error with stable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class SeatBinding:
    """Seat ownership and connection binding."""

    seat_id: int
    user_id: str
    role: str  # human | ai
    joined_at: float
    is_connected: bool = False
    connection_sid: Optional[str] = None
    disconnected_at: Optional[float] = None


@dataclass
class Room:
    """Room state and metadata."""

    room_id: str
    host_user_id: str
    created_at: float
    last_seen_at: float
    status: str = "waiting"  # waiting | playing | closed
    game: Optional[Game] = None
    version: int = 0
    seats: Dict[int, SeatBinding] = field(default_factory=dict)
    join_order: List[str] = field(default_factory=list)
    lock: threading.RLock = field(default_factory=threading.RLock)


class RoomStore:
    """Single-process room store for Flask-SocketIO Step1."""

    def __init__(self, secret_key: str):
        self._rooms: Dict[str, Room] = {}
        self._sid_to_user: Dict[str, str] = {}
        self._sid_to_room: Dict[str, str] = {}
        self._global_lock = threading.RLock()
        self._token_serializer = URLSafeSerializer(secret_key, salt="mahjong-room-auth")

    def issue_user_token(self) -> Dict[str, str]:
        """Create anonymous identity token for socket clients."""
        user_id = f"u_{uuid.uuid4().hex[:12]}"
        token = self._token_serializer.dumps({"user_id": user_id})
        return {"user_id": user_id, "token": token}

    def verify_user_token(self, token: str) -> str:
        """Resolve user_id from signed token."""
        try:
            payload = self._token_serializer.loads(token)
        except BadSignature as exc:
            raise RoomStoreError("INVALID_TOKEN", "無効なトークンです。") from exc
        user_id = payload.get("user_id")
        if not user_id:
            raise RoomStoreError("INVALID_TOKEN", "無効なトークンです。")
        return str(user_id)

    def bind_sid_user(self, sid: str, user_id: str) -> None:
        """Bind socket sid to user identity."""
        with self._global_lock:
            self._sid_to_user[sid] = user_id

    def get_user_by_sid(self, sid: str) -> Optional[str]:
        """Resolve user_id bound to socket sid."""
        with self._global_lock:
            return self._sid_to_user.get(sid)

    def create_room(self, user_id: str, sid: str) -> Dict[str, Any]:
        """Create room and assign creator to seat 0 as host."""
        now = time.time()
        with self._global_lock:
            room_id = self._generate_unique_room_id()
            room = Room(
                room_id=room_id,
                host_user_id=user_id,
                created_at=now,
                last_seen_at=now,
            )
            room.seats[0] = SeatBinding(
                seat_id=0,
                user_id=user_id,
                role="human",
                joined_at=now,
                is_connected=True,
                connection_sid=sid,
            )
            room.join_order.append(user_id)
            self._rooms[room_id] = room
            self._sid_to_room[sid] = room_id
            self._sid_to_user[sid] = user_id
        return {
            "room_id": room_id,
            "seat_id": 0,
            "host_user_id": user_id,
            "version": room.version,
        }

    def join_room(self, room_id: str, user_id: str, sid: str) -> Dict[str, Any]:
        """Join waiting room as human seat, or reconnect to existing seat."""
        room = self._get_room(room_id)
        now = time.time()

        with room.lock:
            room.last_seen_at = now
            existing = self._find_user_seat(room, user_id)
            if existing is not None:
                if existing.role == "ai":
                    raise RoomStoreError("UNAUTHORIZED_ACTION", "AI席には再接続できません。")
                if existing.disconnected_at is not None and now - existing.disconnected_at > RECONNECT_GRACE_SECONDS:
                    raise RoomStoreError("RECONNECT_DENIED", "再接続猶予を過ぎています。")
                existing.is_connected = True
                existing.connection_sid = sid
                existing.disconnected_at = None
                with self._global_lock:
                    self._sid_to_room[sid] = room_id
                    self._sid_to_user[sid] = user_id
                return {
                    "room_id": room_id,
                    "seat_id": existing.seat_id,
                    "host_user_id": room.host_user_id,
                    "version": room.version,
                    "reconnected": True,
                }

            if room.status != "waiting":
                raise RoomStoreError("ROOM_NOT_READY", "対局開始後は参加できません。")

            next_seat = self._next_open_human_seat(room)
            if next_seat is None:
                raise RoomStoreError("ROOM_FULL", "この卓は満席です。")

            room.seats[next_seat] = SeatBinding(
                seat_id=next_seat,
                user_id=user_id,
                role="human",
                joined_at=now,
                is_connected=True,
                connection_sid=sid,
            )
            room.join_order.append(user_id)
            with self._global_lock:
                self._sid_to_room[sid] = room_id
                self._sid_to_user[sid] = user_id
            return {
                "room_id": room_id,
                "seat_id": next_seat,
                "host_user_id": room.host_user_id,
                "version": room.version,
                "reconnected": False,
            }

    def leave_room(self, room_id: str, user_id: str) -> Dict[str, Any]:
        """Leave room explicitly. If no humans remain, close room."""
        room = self._get_room(room_id)

        with room.lock:
            seat = self._find_user_seat(room, user_id)
            if seat is None or seat.role != "human":
                raise RoomStoreError("UNAUTHORIZED_ACTION", "この卓に参加していません。")
            sid = seat.connection_sid
            del room.seats[seat.seat_id]
            room.join_order = [uid for uid in room.join_order if uid != user_id]

            if sid:
                with self._global_lock:
                    self._sid_to_room.pop(sid, None)
                    self._sid_to_user.pop(sid, None)

            human_count = self._human_count(room)
            if human_count == 0:
                room.status = "closed"
                with self._global_lock:
                    self._rooms.pop(room.room_id, None)
                return {
                    "room_id": room.room_id,
                    "closed": True,
                }

            if room.status == "waiting" and room.host_user_id == user_id:
                room.host_user_id = room.join_order[0]

            room.last_seen_at = time.time()
            room.version += 1
            return {
                "room_id": room.room_id,
                "closed": False,
                "host_user_id": room.host_user_id,
                "version": room.version,
            }

    def mark_disconnected(self, sid: str) -> Optional[Dict[str, Any]]:
        """Mark sid as disconnected without leaving room immediately."""
        with self._global_lock:
            room_id = self._sid_to_room.pop(sid, None)
            user_id = self._sid_to_user.pop(sid, None)

        if not room_id or not user_id:
            return None

        room = self._rooms.get(room_id)
        if room is None:
            return None

        with room.lock:
            seat = self._find_user_seat(room, user_id)
            if seat is None:
                return None
            seat.is_connected = False
            seat.connection_sid = None
            seat.disconnected_at = time.time()
            room.last_seen_at = seat.disconnected_at
            return {
                "room_id": room_id,
                "user_id": user_id,
            }

    def start_game(self, room_id: str, user_id: str) -> Dict[str, Any]:
        """Start game by host and auto-fill missing seats with AI."""
        room = self._get_room(room_id)

        with room.lock:
            if room.status != "waiting":
                raise RoomStoreError("ROOM_NOT_READY", "この卓は既に開始済みです。")
            if room.host_user_id != user_id:
                raise RoomStoreError("HOST_ONLY_ACTION", "開始できるのはhostのみです。")
            if self._human_count(room) <= 0:
                raise RoomStoreError("ROOM_NOT_READY", "人間プレイヤーが必要です。")

            self._fill_ai_seats(room)
            game = self._build_game_for_room(room)
            game.start_game()

            room.game = game
            room.status = "playing"
            room.version += 1
            room.last_seen_at = time.time()

            # AIが親の場合のみ自動で手番進行する。
            self._auto_advance_ai(room)
            return {
                "room_id": room.room_id,
                "status": room.status,
                "version": room.version,
            }

    def apply_discard_action(
        self,
        room_id: str,
        user_id: str,
        discard_index: int,
        declare_riichi: bool,
        expected_version: int,
    ) -> Dict[str, Any]:
        """Apply discard action with ownership and version checks."""
        room = self._get_room(room_id)

        with room.lock:
            if room.status != "playing" or room.game is None:
                raise RoomStoreError("ROOM_NOT_READY", "対局が開始されていません。")
            if expected_version != room.version:
                raise RoomStoreError("VERSION_CONFLICT", "状態が更新されています。再同期してください。")

            seat = self._find_user_seat(room, user_id)
            if seat is None or seat.role != "human":
                raise RoomStoreError("UNAUTHORIZED_ACTION", "この席を操作できません。")

            if room.game.current_turn != seat.seat_id:
                raise RoomStoreError("NOT_YOUR_TURN", "現在あなたの手番ではありません。")

            try:
                result = room.game.process_discard(
                    discard_index=discard_index,
                    declare_riichi=declare_riichi,
                )
            except ValueError as exc:
                raise RoomStoreError("INVALID_ACTION", str(exc)) from exc

            if result.get("error"):
                raise RoomStoreError("INVALID_ACTION", str(result.get("error")))

            # 人間入力で止まる状態までAIを自動進行。
            self._auto_advance_ai(room)
            room.version += 1
            room.last_seen_at = time.time()
            return {
                "room_id": room.room_id,
                "version": room.version,
            }

    def apply_call_action(
        self,
        room_id: str,
        user_id: str,
        action: str,
        tiles: Optional[List[str]],
        expected_version: int,
    ) -> Dict[str, Any]:
        """Apply call resolution action with ownership and version checks."""
        room = self._get_room(room_id)

        with room.lock:
            if room.status != "playing" or room.game is None:
                raise RoomStoreError("ROOM_NOT_READY", "対局が開始されていません。")
            if expected_version != room.version:
                raise RoomStoreError("VERSION_CONFLICT", "状態が更新されています。再同期してください。")
            if room.game.phase != "call_wait" or not room.game.pending_calls:
                raise RoomStoreError("INVALID_ACTION", "現在は鳴き処理の受付状態ではありません。")

            seat = self._find_user_seat(room, user_id)
            if seat is None or seat.role != "human":
                raise RoomStoreError("UNAUTHORIZED_ACTION", "この席を操作できません。")

            if not any(item.get("player_id") == seat.seat_id for item in room.game.pending_calls):
                raise RoomStoreError("UNAUTHORIZED_ACTION", "あなたは現在の鳴き対象ではありません。")

            result = room.game.resolve_pending_call(
                player_id=seat.seat_id,
                action=str(action),
                tiles=list(tiles or []),
            )
            if not result.get("ok", False):
                raise RoomStoreError("INVALID_ACTION", str(result.get("error") or "鳴き処理に失敗しました。"))

            self._auto_advance_ai(room)
            room.version += 1
            room.last_seen_at = time.time()
            return {
                "room_id": room.room_id,
                "version": room.version,
                "action": result.get("action", action),
                "result": result,
            }

    def apply_ankan_action(
        self,
        room_id: str,
        user_id: str,
        tile: str,
        expected_version: int,
    ) -> Dict[str, Any]:
        """Apply closed-kan action with ownership and version checks."""
        room = self._get_room(room_id)

        with room.lock:
            if room.status != "playing" or room.game is None:
                raise RoomStoreError("ROOM_NOT_READY", "対局が開始されていません。")
            if expected_version != room.version:
                raise RoomStoreError("VERSION_CONFLICT", "状態が更新されています。再同期してください。")

            seat = self._find_user_seat(room, user_id)
            if seat is None or seat.role != "human":
                raise RoomStoreError("UNAUTHORIZED_ACTION", "この席を操作できません。")

            if room.game.current_turn != seat.seat_id:
                raise RoomStoreError("NOT_YOUR_TURN", "現在あなたの手番ではありません。")
            if room.game.phase != "discard":
                raise RoomStoreError("INVALID_ACTION", "暗槓できる状態ではありません。")

            if not tile:
                raise RoomStoreError("INVALID_ACTION", "tile は必須です。")

            success = room.game.apply_kan(seat.seat_id, tile, is_closed=True)
            if not success:
                raise RoomStoreError("INVALID_ACTION", "暗槓を実行できませんでした。")

            self._auto_advance_ai(room)
            room.version += 1
            room.last_seen_at = time.time()
            return {
                "room_id": room.room_id,
                "version": room.version,
                "action": "ankan",
                "result": {"ok": True, "action": "ankan"},
            }

    def apply_tsumo_action(
        self,
        room_id: str,
        user_id: str,
        win_tile: Optional[str],
        expected_version: int,
    ) -> Dict[str, Any]:
        """Apply tsumo action with ownership and version checks."""
        room = self._get_room(room_id)

        with room.lock:
            if room.status != "playing" or room.game is None:
                raise RoomStoreError("ROOM_NOT_READY", "対局が開始されていません。")
            if expected_version != room.version:
                raise RoomStoreError("VERSION_CONFLICT", "状態が更新されています。再同期してください。")

            seat = self._find_user_seat(room, user_id)
            if seat is None or seat.role != "human":
                raise RoomStoreError("UNAUTHORIZED_ACTION", "この席を操作できません。")

            if room.game.current_turn != seat.seat_id:
                raise RoomStoreError("NOT_YOUR_TURN", "現在あなたの手番ではありません。")
            if room.game.phase != "discard":
                raise RoomStoreError("INVALID_ACTION", "ツモ和了できる状態ではありません。")
            if not room.game.check_agari(seat.seat_id):
                raise RoomStoreError("INVALID_ACTION", "ツモ和了の条件を満たしていません。")

            player_hand = room.game.players[seat.seat_id].hand.to_list()
            resolved_win_tile = str(win_tile) if win_tile else (player_hand[-1] if player_hand else None)
            if not resolved_win_tile:
                raise RoomStoreError("INVALID_ACTION", "win_tile を特定できません。")

            result = room.game.check_and_calculate_win(
                player_id=seat.seat_id,
                win_tile=resolved_win_tile,
                is_tsumo=True,
                is_riichi=bool(getattr(room.game.players[seat.seat_id], "is_riichi", False)),
            )
            if not result.get("agari", False):
                raise RoomStoreError("INVALID_ACTION", "ツモ和了の条件を満たしていません。")

            self._auto_advance_ai(room)
            room.version += 1
            room.last_seen_at = time.time()
            return {
                "room_id": room.room_id,
                "version": room.version,
                "action": "tsumo",
                "result": result,
            }

    def snapshot_for_viewer(self, room_id: str, user_id: str) -> Dict[str, Any]:
        """Create room/game snapshot with viewer-based hand redaction."""
        room = self._get_room(room_id)

        with room.lock:
            seat = self._find_user_seat(room, user_id)
            if seat is None or seat.role != "human":
                raise RoomStoreError("UNAUTHORIZED_ACTION", "この卓を閲覧できません。")

            if room.status == "waiting" or room.game is None:
                return {
                    "room_id": room.room_id,
                    "status": room.status,
                    "host_user_id": room.host_user_id,
                    "version": room.version,
                    "viewer_seat_id": seat.seat_id,
                    "seats": self._seat_summaries(room),
                }

            payload = build_state_response(room.game, {})
            viewer_seat = seat.seat_id

            masked_hands: List[List[str]] = []
            for pid, hand in enumerate(payload.get("hands", [])):
                if pid == viewer_seat:
                    masked_hands.append(hand)
                else:
                    masked_hands.append(["back"] * len(hand))
            payload["hands"] = masked_hands

            shanten_list = payload.get("shanten_list", [])
            payload["shanten_list"] = [
                val if pid == viewer_seat else None
                for pid, val in enumerate(shanten_list)
            ]

            for key in ["furiten_list", "same_turn_furiten", "missed_ron_furiten"]:
                values = payload.get(key, [])
                payload[key] = [
                    val if pid == viewer_seat else None
                    for pid, val in enumerate(values)
                ]

            viewer_player = room.game.players[viewer_seat]
            payload["available_ankan_tiles"] = (
                room.game.check_available_ankan(viewer_seat)
                if room.game.current_turn == viewer_seat and room.game.phase == "discard"
                else []
            )
            payload["available_calls"] = [
                item for item in payload.get("available_calls", [])
                if item.get("player_id") == viewer_seat
            ]
            payload["can_tsumo_agari"] = (
                room.game.check_agari(viewer_seat)
                if room.game.current_turn == viewer_seat and room.game.phase == "discard"
                else False
            )
            payload["can_riichi"] = (
                room.game.can_declare_riichi(viewer_seat)
            )

            payload["room_id"] = room.room_id
            payload["status"] = room.status
            payload["version"] = room.version
            payload["viewer_seat_id"] = viewer_seat
            payload["host_user_id"] = room.host_user_id
            return payload

    def get_connected_clients(self, room_id: str) -> List[Tuple[str, str]]:
        """Return connected human clients as (user_id, sid)."""
        room = self._get_room(room_id)
        result: List[Tuple[str, str]] = []
        with room.lock:
            for seat in room.seats.values():
                if seat.role != "human":
                    continue
                if seat.is_connected and seat.connection_sid:
                    result.append((seat.user_id, seat.connection_sid))
        return result

    def get_room_for_sid(self, sid: str) -> Optional[str]:
        """Resolve room_id by socket sid."""
        with self._global_lock:
            return self._sid_to_room.get(sid)

    def _build_game_for_room(self, room: Room) -> Game:
        game = Game(num_players=4, human_player_id=0)
        game.players = []
        for seat_id in range(4):
            seat = room.seats.get(seat_id)
            if seat and seat.role == "human":
                game.players.append(Player(seat_id, is_ai=False))
            else:
                game.players.append(AIPlayer(seat_id))
        return game

    def _auto_advance_ai(self, room: Room) -> None:
        """Advance game automatically while only AI decisions are pending."""
        if room.game is None:
            return

        safety = 0
        while safety < 50:
            safety += 1
            game = room.game
            if game.is_game_over:
                return

            if game.phase == "call_wait" and game.pending_calls:
                pending = list(game.pending_calls)
                human_pending = [c for c in pending if not self._is_ai_seat(room, c["player_id"]) ]
                for call in pending:
                    pid = call["player_id"]
                    if not self._is_ai_seat(room, pid):
                        continue
                    calls = call.get("calls", {})
                    action = "ron" if calls.get("can_ron") else "pass"
                    game.resolve_pending_call(player_id=pid, action=action, tiles=[])
                if human_pending and game.phase == "call_wait":
                    return
                continue

            if game.phase != "discard":
                return

            turn = game.current_turn
            if not self._is_ai_seat(room, turn):
                return

            ai_player = game.players[turn]
            discard_index = ai_player.choose_discard()
            result = game.process_discard(discard_index=discard_index)
            if result.get("error"):
                return

    def _is_ai_seat(self, room: Room, seat_id: int) -> bool:
        seat = room.seats.get(seat_id)
        return bool(seat and seat.role == "ai")

    def _fill_ai_seats(self, room: Room) -> None:
        now = time.time()
        for seat_id in range(4):
            if seat_id in room.seats:
                continue
            room.seats[seat_id] = SeatBinding(
                seat_id=seat_id,
                user_id=f"ai_{seat_id}",
                role="ai",
                joined_at=now,
                is_connected=False,
                connection_sid=None,
            )

    def _seat_summaries(self, room: Room) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for seat_id in range(4):
            seat = room.seats.get(seat_id)
            if seat is None:
                rows.append({"seat_id": seat_id, "occupied": False})
                continue
            rows.append(
                {
                    "seat_id": seat_id,
                    "occupied": True,
                    "role": seat.role,
                    "is_connected": seat.is_connected,
                    "is_host": seat.user_id == room.host_user_id,
                }
            )
        return rows

    def _find_user_seat(self, room: Room, user_id: str) -> Optional[SeatBinding]:
        for seat in room.seats.values():
            if seat.user_id == user_id:
                return seat
        return None

    def _next_open_human_seat(self, room: Room) -> Optional[int]:
        for seat_id in range(4):
            seat = room.seats.get(seat_id)
            if seat is None:
                return seat_id
        return None

    def _human_count(self, room: Room) -> int:
        return sum(1 for s in room.seats.values() if s.role == "human")

    def _generate_unique_room_id(self) -> str:
        for _ in range(ROOM_ID_MAX_RETRY):
            room_id = "".join(random.choice(ROOM_ID_ALPHABET) for _ in range(ROOM_ID_LENGTH))
            if room_id not in self._rooms:
                return room_id
        raise RoomStoreError("ROOM_ID_EXHAUSTED", "room_id生成に失敗しました。")

    def _get_room(self, room_id: str) -> Room:
        with self._global_lock:
            room = self._rooms.get(room_id)
        if room is None:
            raise RoomStoreError("ROOM_NOT_FOUND", "卓が見つかりません。")
        return room