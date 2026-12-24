"""Real-time events: chat, presence, typing, moderation (mute/kick/ban/unban/delete), VVS group calls,
1:1 direct calls (friends/family only, with ringing), watch-together, P2P file-transfer signaling,
game sessions with premium gating, admin live logs."""
import uuid, re, time, random
from datetime import datetime, timezone
from flask import request
from flask_socketio import emit, join_room, leave_room, disconnect
from db import db
from modules.utils import current_user, get_client_ip

ADMIN_LOG_ROOM = "__admin_live_logs__"
PREMIUM_GAME_IDS = ["poker", "racing", "fighting"]
_connected = {}
_together = {}
_game_rooms = {}
_together_hosts = {}
_collab = {}
ONLINE_GAMES = {"tictactoe", "connect4"}
_now = lambda: datetime.now(timezone.utc).isoformat()


def _store(rid):
    if rid in db.data["public_rooms"]: return db.data["public_rooms"], rid
    if rid in db.data["private_rooms"]: return db.data["private_rooms"], rid
    return None, None


def _in_room(username, rid):
    s, r = _store(rid)
    if not s: return False
    room = s[r]
    return username in (room.get("members") or []) or room.get("admin") == username or rid.startswith("global-")


def _size(sio, name):
    try: return len(sio.server.manager.rooms.get("/", {}).get(name, {}))
    except Exception: return 0


def _game_leave_sid(sid):
    for key, room in list(_game_rooms.items()):
        if sid in room["sids"]:
            name = room["sids"].pop(sid)
            if name not in room["sids"].values() and name in room["players"]: room["players"].remove(name)
            gr = f"__game::{key[0]}::{key[1]}__"
            emit("game_room_state", {"game_room": gr, "players": room["players"], "left": name}, room=gr)
            if not room["players"]: _game_rooms.pop(key, None)


def register_socket_events(socketio):
    me = lambda: _connected.get(request.sid, {})

    @socketio.on("connect")
    def on_connect():
        u = current_user(); ip = get_client_ip()
        if db.is_ip_banned(ip): disconnect(); return
        _connected[request.sid] = {"username": u["username"] if u else None, "current_room": None, "presence": "active"}
        if u:
            join_room(f"user::{u['username']}")
            db.data["sessions"][request.sid] = {"username": u["username"], "ip": ip, "created_at": _now(), "last_seen": _now(), "presence": "active"}; db.save()

    @socketio.on("disconnect")
    def on_disconnect():
        c = _connected.pop(request.sid, None); db.data["sessions"].pop(request.sid, None)
        _game_leave_sid(request.sid)
        for k in [k for k, v in _together_hosts.items() if v == (c or {}).get("username")]: _together_hosts.pop(k, None)
        if c and c.get("current_room") and _store(c["current_room"])[0]:
            emit("presence_update", {"username": c["username"], "status": "offline"}, room=c["current_room"])
        db.save()

    @socketio.on("presence_change")
    def on_presence(data):
        st = data.get("status"); c = _connected.get(request.sid)
        if st not in ("active", "idle", "offline") or not c: return
        c["presence"] = st
        if request.sid in db.data["sessions"]: db.data["sessions"][request.sid]["presence"] = st
        if c["current_room"]: emit("presence_update", {"username": c["username"], "status": st}, room=c["current_room"])

    @socketio.on("join_chat_room")
    def on_join(data):
        s, rid = _store(data.get("room_id"))
        if not s: emit("error_message", {"error": "Room not found."}); return
        room = s[rid]; c = me(); name = c.get("username")
        if name and name in room.get("banned_users", []): emit("error_message", {"error": "You are banned from this room."}); return
        join_room(rid); c["current_room"] = rid
        emit("joined_room", {"room_id": rid, "recent_messages": room["messages"][-100:], "muted_users": room.get("muted_users", []),
             "banned_users": room.get("banned_users", []), "members": room.get("members"), "room_admin": room.get("admin")})
        emit("presence_update", {"username": name, "status": "active"}, room=rid)

    @socketio.on("leave_chat_room")
    def on_leave(data):
        leave_room(data.get("room_id")); c = _connected.get(request.sid)
        if c: c["current_room"] = None

    @socketio.on("typing")
    def on_typing(data):
        n = me().get("username")
        if data.get("room_id"): emit("typing", {"username": n}, room=data["room_id"], include_self=False)
        if data.get("target_user"): emit("dm_typing", {"from": n}, room=f"user::{data['target_user']}")

    @socketio.on("send_message")
    def on_send(data):
        s, rid = _store(data.get("room_id")); text = (data.get("text") or "").strip(); name = me().get("username")
        if not s or not name or not text or len(text) > 2000: return
        room = s[rid]
        if name in room.get("muted_users", []) or name in room.get("banned_users", []): emit("error_message", {"error": "You cannot send messages in this room."}); return
        m = {"id": str(uuid.uuid4()), "username": name, "text": text, "sent_at": _now()}
        room["messages"].append(m); room["messages"] = room["messages"][-5000:]
        db.data["meta"]["total_messages_sent"] += 1; db.save(); emit("new_message", m, room=rid)
        from modules.push import send_push_to_user, is_user_inactive
        for mem in room.get("members") or []:
            if mem != name and is_user_inactive(mem): send_push_to_user(mem, f"{name} in {room.get('name','a room')}", text[:120], "/prchat")

    @socketio.on("moderate_action")
    def on_moderate(data):
        s, rid = _store(data.get("room_id")); name = me().get("username")
        if not s or not name: return
        room = s[rid]; au = db.data["users"].get(name, {}); target = data.get("username"); action = data.get("action")
        if not (au.get("role") in ("admin", "moderator") or room.get("admin") == name): emit("error_message", {"error": "You don't have permission to do that."}); return
        if action == "mute" and target not in room["muted_users"]: room["muted_users"].append(target)
        elif action == "unmute": room["muted_users"] = [u for u in room["muted_users"] if u != target]
        elif action == "ban_room" and target not in room["banned_users"]: room["banned_users"].append(target)
        elif action == "unban_room": room["banned_users"] = [u for u in room["banned_users"] if u != target]
        elif action == "delete_message": room["messages"] = [m for m in room["messages"] if m["id"] != data.get("message_id")]
        elif action == "kick":
            if target in (room.get("members") or []): room["members"].remove(target)
            emit("force_leave_room", {"room_id": rid, "username": target}, room=rid)
        db.save()
        emit("room_moderation_update", {"action": action, "target": target, "message_id": data.get("message_id"), "muted_users": room.get("muted_users", []),
             "banned_users": room.get("banned_users", []), "members": room.get("members")}, room=rid)

    @socketio.on("vvs_join")
    def vvs_join(data):
        s, rid = _store(data.get("room_id")); name = me().get("username")
        if not s or not name or s[rid].get("type") != "vvs": return
        room = s[rid]; join_room(f"vvs::{rid}"); parts = room.setdefault("participants", [])
        if name not in parts: parts.append(name)
        db.save(); emit("vvs_peer_joined", {"username": name}, room=f"vvs::{rid}", include_self=False); emit("vvs_participants", {"participants": parts})

    @socketio.on("vvs_signal")
    def vvs_signal(data): emit("vvs_signal", {"from": me().get("username"), "payload": data.get("payload")}, room=f"vvs::{data.get('room_id')}", include_self=False)

    @socketio.on("vvs_leave")
    def vvs_leave(data):
        s, rid = _store(data.get("room_id")); name = me().get("username"); leave_room(f"vvs::{rid}")
        if s and name: s[rid]["participants"] = [p for p in s[rid].get("participants", []) if p != name]; db.save()
        emit("vvs_peer_left", {"username": name}, room=f"vvs::{rid}")

    @socketio.on("direct_call_invite")
    def call_invite(data):
        caller, target = me().get("username"), data.get("target")
        if not caller or not target: return
        if not db.feature_enabled("direct_calls") or not (db.are_friends(caller, target) or db.is_family_linked(caller, target)):
            emit("error_message", {"error": "Direct calls are only available between friends or family-linked accounts."}); return
        cid = str(uuid.uuid4())
        emit("direct_call_incoming", {"call_id": cid, "from": caller, "call_type": data.get("call_type", "video")}, room=f"user::{target}")
        from modules.push import send_push_to_user, is_user_inactive
        if is_user_inactive(target): send_push_to_user(target, f"Incoming call from {caller}", "Tap to answer", "/friends")
        emit("direct_call_ringing", {"call_id": cid, "target": target})

    @socketio.on("direct_call_response")
    def call_response(data): emit("direct_call_response", {"from": me().get("username"), "accepted": bool(data.get("accepted")), "call_id": data.get("call_id")}, room=f"user::{data.get('target')}")

    @socketio.on("direct_call_signal")
    def call_signal(data): emit("direct_call_signal", {"from": me().get("username"), "payload": data.get("payload"), "call_id": data.get("call_id")}, room=f"user::{data.get('target')}")

    @socketio.on("direct_call_end")
    def call_end(data): emit("direct_call_end", {"from": me().get("username"), "call_id": data.get("call_id")}, room=f"user::{data.get('target')}")

    @socketio.on("admin_subscribe_logs")
    def admin_sub():
        u = current_user()
        if u and u.get("role") == "admin": join_room(ADMIN_LOG_ROOM); emit("admin_subscribed", {"success": True})

    @socketio.on("join_moderator_room")
    def join_mod():
        u = db.data["users"].get(me().get("username"), {})
        if u.get("role") in ("admin", "moderator"): join_room("__moderator_room__"); emit("moderator_chat_history", {"messages": db.data.get("moderator_chat", [])[-200:]})

    @socketio.on("moderator_chat_message")
    def mod_chat(data):
        n = me().get("username"); u = db.data["users"].get(n, {}); text = (data.get("text") or "").strip()[:2000]
        if u.get("role") not in ("admin", "moderator") or not text: return
        m = {"username": n, "text": text, "sent_at": _now()}
        db.data.setdefault("moderator_chat", []).append(m); db.data["moderator_chat"] = db.data["moderator_chat"][-2000:]; db.save()
        emit("moderator_chat_message", m, room="__moderator_room__")

    stat = lambda kind, i: f"__{kind}_online::{i}__"

    @socketio.on("app_enter")
    def app_enter(data):
        a = data.get("app_id")
        if not a: return
        db.data["app_stats"].setdefault(a, {"uses": 0})["uses"] += 1; db.save(); join_room(stat("app", a))
        emit("app_online_count", {"app_id": a, "count": _size(socketio, stat("app", a))}, room=stat("app", a))

    @socketio.on("game_enter")
    def game_enter(data):
        g, rid = data.get("game_id"), data.get("room_id"); name = me().get("username")
        if not g: return
        if rid and not _in_room(name, rid): emit("error_message", {"error": "You must be a member of that room to play there."}); return
        u = db.data["users"].get(name)
        if u:
            from modules.economy import can_play_game, complete_task
            if not can_play_game(u, g, PREMIUM_GAME_IDS): emit("error_message", {"error": "This game requires a Game Pass or unlock from the Marketplace."}); return
            complete_task(name, "first_game")
        db.data["game_stats"].setdefault(g, {"plays": 0})["plays"] += 1; db.save()
        room = f"__game::{g}::{rid or 'solo-' + (name or request.sid)}__"; join_room(room); join_room(stat("game", g))
        emit("game_joined", {"game_id": g, "game_room": room}); emit("game_online_count", {"game_id": g, "count": _size(socketio, stat("game", g))}, room=stat("game", g))

    @socketio.on("game_room_join")
    def game_room_join(data):
        g = data.get("game_id"); code = re.sub(r"[^A-Za-z0-9]", "", str(data.get("code") or "")).upper()[:12]; name = me().get("username")
        if g not in ONLINE_GAMES or len(code) < 3 or not name: emit("error_message", {"error": "Pick a room code of 3-12 letters/numbers."}); return
        room = _game_rooms.setdefault((g, code), {"players": [], "sids": {}})
        if name not in room["players"]:
            if len(room["players"]) >= 2: emit("error_message", {"error": "That room already has two players."}); return
            room["players"].append(name)
        room["sids"][request.sid] = name; gr = f"__game::{g}::{code}__"; join_room(gr)
        if len(_game_rooms) > 500: _game_rooms.pop(next(iter(_game_rooms)))
        emit("game_room_state", {"game_room": gr, "players": room["players"]}, room=gr)

    @socketio.on("game_room_leave")
    def game_room_leave(data): _game_leave_sid(request.sid)

    @socketio.on("game_move")
    def game_move(data):
        m = re.match(r"^__game::([a-z0-9_]+)::([A-Z0-9]{3,12})__$", str(data.get("game_room") or ""))
        if not m: return
        room = _game_rooms.get((m.group(1), m.group(2)))
        if not room or request.sid not in room["sids"] or len(str(data.get("move"))) > 500: return  # only players in that room can move
        emit("game_move", {"from": me().get("username"), "move": data.get("move")}, room=data["game_room"], include_self=False)

    @socketio.on("watch_join")
    def watch_join(data):
        rid = data.get("room_id")
        if not rid or not _in_room(me().get("username"), rid): return
        join_room(f"watch::{rid}"); room = db.data["public_rooms"].get(rid) or db.data["private_rooms"].get(rid) or {}
        emit("watch_state", room.get("watch_state") or {"source": "youtube", "video_id": None, "url": None, "playing": False, "time": 0})

    @socketio.on("watch_control")
    def watch_control(data):
        s, rid = _store(data.get("room_id")); name = me().get("username")
        if not s or not name: return
        room = s[rid]; u = db.data["users"].get(name, {})
        if not (room.get("admin") == name or u.get("role") in ("admin", "moderator")): emit("error_message", {"error": "Only the room owner or a moderator can control playback."}); return
        st = room.setdefault("watch_state", {"source": "youtube", "video_id": None, "url": None, "playing": False, "time": 0})
        a, src = data.get("action"), data.get("source", "youtube")
        if src != "youtube":
            from modules.economy import is_item_active
            if not is_item_active(u, "watch_together_any_link"): emit("error_message", {"error": "Non-YouTube Watch Together needs the 'Any Link' Marketplace unlock."}); return
        if a == "load": st.update({"source": src, "video_id": data.get("video_id"), "url": data.get("url"), "playing": False, "time": 0})
        elif a in ("play", "pause"): st["playing"] = a == "play"; st["time"] = data.get("time", st["time"])
        elif a == "seek": st["time"] = data.get("time", st["time"])
        db.save(); emit("watch_state", st, room=f"watch::{rid}")

    @socketio.on("file_transfer_offer")
    def ft_offer(data):
        s, t = me().get("username"), data.get("target")
        if not s or not t: return
        if not db.can_dm(s, t): emit("error_message", {"error": "File transfer is only allowed between the same age tier, or family-linked accounts."}); return
        emit("file_transfer_offer", {"from": s, "file_name": data.get("file_name"), "file_size": data.get("file_size"), "transfer_id": data.get("transfer_id")}, room=f"user::{t}")

    @socketio.on("file_transfer_response")
    def ft_response(data): emit("file_transfer_response", {"from": me().get("username"), "accepted": bool(data.get("accepted")), "transfer_id": data.get("transfer_id")}, room=f"user::{data.get('target')}")

    @socketio.on("file_transfer_signal")
    def ft_signal(data): emit("file_transfer_signal", {"from": me().get("username"), "payload": data.get("payload"), "transfer_id": data.get("transfer_id")}, room=f"user::{data.get('target')}")


    # ---------- Together: shared listening / reading (friends, family-linked, or members of a room incl. VVS) ----------
    def _together_ok(key, name):
        parts = (key or "").split("::")
        if not name: return False
        if parts[0] == "room" and len(parts) == 2: return _in_room(name, parts[1])
        if parts[0] == "pair" and len(parts) == 3 and name in parts[1:]:
            other = parts[2] if parts[1] == name else parts[1]
            return db.are_friends(name, other) or db.is_family_linked(name, other)
        return False

    @socketio.on("together_join")
    def together_join(data):
        key, name = data.get("key"), me().get("username")
        if not _together_ok(key, name): emit("error_message", {"error": "You can't join that session."}); return
        join_room(f"together::{key}")
        emit("together_state", _together.get(key) or {}); emit("together_chat", {"system": True, "text": f"{name} joined"}, room=f"together::{key}")

    @socketio.on("together_leave")
    def together_leave(data):
        key, name = data.get("key"), me().get("username"); leave_room(f"together::{key}")
        if _together_hosts.get(key) == name: _together_hosts.pop(key, None)
        emit("together_chat", {"system": True, "text": f"{name} left"}, room=f"together::{key}")

    @socketio.on("together_state")
    def together_state(data):
        key, name = data.get("key"), me().get("username"); st = data.get("state")
        if not _together_ok(key, name) or not isinstance(st, dict) or len(str(st)) > 3000: return
        host = _together_hosts.get(key)
        if host and host != name: emit("error_message", {"error": f"{host} is hosting — only the host controls playback."}); return
        if not host:
            from modules.passes import has_feature
            if not has_feature(db.data["users"].get(name), "together_host"): emit("error_message", {"error": "Hosting a shared session needs a Host Pass (guests join free)."}); return
            _together_hosts[key] = name
        st["by"] = name; _together[key] = st
        if len(_together) > 500: _together.pop(next(iter(_together)))
        emit("together_state", st, room=f"together::{key}", include_self=False)

    @socketio.on("together_chat")
    def together_chat(data):
        key, name = data.get("key"), me().get("username"); text = (data.get("text") or "").strip()[:600]
        if not _together_ok(key, name) or not text: return
        emit("together_chat", {"username": name, "text": text, "ai": bool(data.get("ai"))}, room=f"together::{key}")

    @socketio.on("together_invite")
    def together_invite(data):
        name, target, page = me().get("username"), data.get("target"), data.get("page")
        if not name or not target or page not in ("music", "reading"): return
        if not (db.are_friends(name, target) or db.is_family_linked(name, target)): emit("error_message", {"error": "You can only invite friends."}); return
        from modules.passes import has_feature
        if not has_feature(db.data["users"].get(name), "together_host"): emit("error_message", {"error": "Hosting a shared session needs a Host Pass (guests join free)."}); return
        key = "pair::" + "::".join(sorted([name, target]))
        emit("together_invited", {"from": name, "page": page, "key": key}, room=f"user::{target}"); emit("together_key", {"key": key})


    # ---------- Collab sessions (DevLab code / Creator Studio): the host pays a small fee, guests join free ----------
    @socketio.on("collab_start")
    def collab_start(data):
        name = me().get("username"); kind = data.get("kind") if data.get("kind") in ("code", "daw", "board", "poster", "voxel") else "code"; u = db.data["users"].get(name)
        if not u or u.get("is_temp") or not db.feature_enabled("collab"): emit("error_message", {"error": "Collab sessions aren't available."}); return
        fee = int(db.data.get("economy_settings", {}).get("collab_fee", 10))
        for k in [k for k, v in _collab.items() if time.time() - v["created"] > 10800]: _collab.pop(k, None)
        if u.get("bc_coins", 0) < fee: emit("error_message", {"error": f"A collab session costs {fee} BC Coins."}); return
        db.add_coins(name, -fee, f"Collab session ({kind})"); db.save(); code = "".join(random.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
        _collab[code] = {"host": name, "members": [name], "kind": kind, "text": data.get("text", "")[:200000], "created": time.time()}; join_room(f"collab::{code}")
        emit("collab_started", {"code": code, "kind": kind, "fee": fee, "new_balance": u["bc_coins"]})

    @socketio.on("collab_join")
    def collab_join(data):
        name = me().get("username"); code = str(data.get("code") or "").upper().strip(); s = _collab.get(code)
        if not name or not s: emit("error_message", {"error": "That collab code isn't valid (or it expired)."}); return
        if name not in s["members"]:
            if len(s["members"]) >= 6: emit("error_message", {"error": "This session is full."}); return
            if not db.can_dm(s["host"], name): emit("error_message", {"error": "You can only join sessions with people in your age tier (or family-linked)."}); return
            s["members"].append(name)
        join_room(f"collab::{code}"); emit("collab_state", {"code": code, "kind": s["kind"], "text": s["text"], "host": s["host"], "members": s["members"]}); emit("collab_members", {"members": s["members"]}, room=f"collab::{code}")

    @socketio.on("collab_text")
    def collab_text(data):
        name = me().get("username"); code = str(data.get("code") or "").upper(); s = _collab.get(code); text = data.get("text")
        if not s or name not in s["members"] or not isinstance(text, str) or len(text) > 200000: return
        s["text"] = text; emit("collab_text", {"text": text, "by": name}, room=f"collab::{code}", include_self=False)

    @socketio.on("collab_leave")
    def collab_leave(data):
        name = me().get("username"); code = str(data.get("code") or "").upper(); s = _collab.get(code); leave_room(f"collab::{code}")
        if s and name in s["members"]:
            s["members"].remove(name); emit("collab_members", {"members": s["members"]}, room=f"collab::{code}")
            if not s["members"]: _collab.pop(code, None)
