"""Flask-SocketIO handlers for room-based multiplayer Step1."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from flask_socketio import SocketIO, emit, join_room, leave_room

from web_services.room_store import RoomStore, RoomStoreError


def register_socket_handlers(socketio: SocketIO, store: RoomStore) -> None:
    """Register all socket handlers."""

    def _resolve_user(payload: Dict[str, Any]) -> Tuple[str, Optional[str]]:
        token = payload.get("token")
        if token:
            user_id = store.verify_user_token(str(token))
            store.bind_sid_user(_sid(), user_id)
            return user_id, str(token)

        user_id = store.get_user_by_sid(_sid())
        if user_id:
            return user_id, None

        issued = store.issue_user_token()
        user_id = issued["user_id"]
        store.bind_sid_user(_sid(), user_id)
        return user_id, issued["token"]

    def _sid() -> str:
        from flask import request

        return request.sid

    def _error_payload(exc: RoomStoreError) -> Dict[str, Any]:
        return {"ok": False, "code": exc.code, "error": exc.message}

    def _broadcast_room_state(room_id: str) -> None:
        for user_id, sid in store.get_connected_clients(room_id):
            try:
                snapshot = store.snapshot_for_viewer(room_id, user_id)
            except RoomStoreError:
                continue
            socketio.emit("game:state", snapshot, to=sid)

    @socketio.on("connect")
    def handle_connect(auth: Optional[Dict[str, Any]] = None):
        payload = auth if isinstance(auth, dict) else {}
        try:
            user_id, maybe_token = _resolve_user(payload)
            return {
                "ok": True,
                "user_id": user_id,
                "token": maybe_token,
            }
        except RoomStoreError as exc:
            return _error_payload(exc)

    @socketio.on("disconnect")
    def handle_disconnect():
        result = store.mark_disconnected(_sid())
        if not result:
            return
        room_id = result["room_id"]
        _broadcast_room_state(room_id)

    @socketio.on("auth:issue")
    def handle_auth_issue(_payload: Optional[Dict[str, Any]] = None):
        issued = store.issue_user_token()
        store.bind_sid_user(_sid(), issued["user_id"])
        return {"ok": True, **issued}

    @socketio.on("room:create")
    def handle_room_create(payload: Optional[Dict[str, Any]] = None):
        payload = payload or {}
        try:
            user_id, maybe_token = _resolve_user(payload)
            created = store.create_room(user_id=user_id, sid=_sid())
            join_room(created["room_id"])
            snapshot = store.snapshot_for_viewer(created["room_id"], user_id)
            return {
                "ok": True,
                **created,
                "user_id": user_id,
                "token": maybe_token,
                "state": snapshot,
            }
        except RoomStoreError as exc:
            return _error_payload(exc)

    @socketio.on("room:join")
    def handle_room_join(payload: Optional[Dict[str, Any]] = None):
        payload = payload or {}
        room_id = str(payload.get("room_id", "")).strip().upper()
        if not room_id:
            return {"ok": False, "code": "ROOM_NOT_FOUND", "error": "room_id は必須です。"}

        try:
            user_id, maybe_token = _resolve_user(payload)
            joined = store.join_room(room_id=room_id, user_id=user_id, sid=_sid())
            join_room(room_id)
            snapshot = store.snapshot_for_viewer(room_id, user_id)
            _broadcast_room_state(room_id)
            return {
                "ok": True,
                **joined,
                "user_id": user_id,
                "token": maybe_token,
                "state": snapshot,
            }
        except RoomStoreError as exc:
            return _error_payload(exc)

    @socketio.on("room:leave")
    def handle_room_leave(payload: Optional[Dict[str, Any]] = None):
        payload = payload or {}
        room_id = str(payload.get("room_id", "")).strip().upper()
        if not room_id:
            return {"ok": False, "code": "ROOM_NOT_FOUND", "error": "room_id は必須です。"}

        try:
            user_id, _ = _resolve_user(payload)
            result = store.leave_room(room_id=room_id, user_id=user_id)
            leave_room(room_id)
            if not result.get("closed", False):
                _broadcast_room_state(room_id)
            return {"ok": True, **result}
        except RoomStoreError as exc:
            return _error_payload(exc)

    @socketio.on("room:start_game")
    def handle_start_game(payload: Optional[Dict[str, Any]] = None):
        payload = payload or {}
        room_id = str(payload.get("room_id", "")).strip().upper()
        if not room_id:
            return {"ok": False, "code": "ROOM_NOT_FOUND", "error": "room_id は必須です。"}

        try:
            user_id, _ = _resolve_user(payload)
            result = store.start_game(room_id=room_id, user_id=user_id)
            emit("room:game_started", result, to=room_id)
            _broadcast_room_state(room_id)
            return {"ok": True, **result}
        except RoomStoreError as exc:
            return _error_payload(exc)

    @socketio.on("game:request_state")
    def handle_request_state(payload: Optional[Dict[str, Any]] = None):
        payload = payload or {}
        room_id = str(payload.get("room_id", "")).strip().upper()
        if not room_id:
            return {"ok": False, "code": "ROOM_NOT_FOUND", "error": "room_id は必須です。"}

        try:
            user_id, _ = _resolve_user(payload)
            snapshot = store.snapshot_for_viewer(room_id, user_id)
            return {"ok": True, "state": snapshot}
        except RoomStoreError as exc:
            return _error_payload(exc)

    @socketio.on("game:action")
    def handle_game_action(payload: Optional[Dict[str, Any]] = None):
        payload = payload or {}
        room_id = str(payload.get("room_id", "")).strip().upper()
        action = payload.get("action") or {}
        action_type = action.get("type")

        if not room_id:
            return {"ok": False, "code": "ROOM_NOT_FOUND", "error": "room_id は必須です。"}

        try:
            user_id, _ = _resolve_user(payload)
            expected_version = int(payload.get("expected_version"))

            if action_type == "discard":
                discard_index = int(action.get("discard_index"))
                declare_riichi = bool(action.get("declare_riichi", False))
                result = store.apply_discard_action(
                    room_id=room_id,
                    user_id=user_id,
                    discard_index=discard_index,
                    declare_riichi=declare_riichi,
                    expected_version=expected_version,
                )
            elif action_type == "call":
                call_action = str(action.get("call_action", "")).strip().lower()
                result = store.apply_call_action(
                    room_id=room_id,
                    user_id=user_id,
                    action=call_action,
                    tiles=action.get("tiles", []),
                    expected_version=expected_version,
                )
            elif action_type == "ankan":
                result = store.apply_ankan_action(
                    room_id=room_id,
                    user_id=user_id,
                    tile=str(action.get("tile", "")).strip(),
                    expected_version=expected_version,
                )
            elif action_type == "tsumo":
                win_tile = action.get("win_tile")
                result = store.apply_tsumo_action(
                    room_id=room_id,
                    user_id=user_id,
                    win_tile=str(win_tile) if win_tile else None,
                    expected_version=expected_version,
                )
            else:
                return {
                    "ok": False,
                    "code": "INVALID_ACTION",
                    "error": "未対応の action.type です。",
                }

            _broadcast_room_state(room_id)
            return {"ok": True, **result}
        except (TypeError, ValueError):
            return {
                "ok": False,
                "code": "INVALID_ACTION",
                "error": "action payload または expected_version が不正です。",
            }
        except RoomStoreError as exc:
            return _error_payload(exc)
