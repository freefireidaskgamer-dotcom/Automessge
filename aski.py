import asyncio
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import random
import threading
import uuid
from telethon import TelegramClient, Button, events
from telethon.errors import FloodWaitError, PeerFloodError, SessionPasswordNeededError, UserPrivacyRestrictedError
from telethon.sessions import StringSession

# =========================================================================
# MULTI-ACCOUNT VIP BOT (MULTI-USER ISOLATED + ADMIN USER DATA + TIME DATA + BOT MESSAGE)
# =========================================================================
api_id = int(os.getenv("TG_API_ID", "33881359"))
api_hash = os.getenv("TG_API_HASH", "7f44d8e1ba57e4b58ed3832b94a150d1").strip()

LOG_BOT_TOKEN = os.getenv("LOG_BOT_TOKEN", "8999778583:AAESNILruFHYtg_ttdynaKb-ghETGffvrUQ").strip()
ADMIN_CHAT_ID = int(os.getenv("LOG_CHAT_ID", "7161571409"))

ENABLE_HEALTH_SERVER = os.getenv("ENABLE_HEALTH_SERVER", "1").strip() == "1"
PORT = int(os.getenv("PORT", "8080"))

DEFAULT_DM_MESSAGE = (
    "FREE LIKE KE LIYE YE BOT TRY KARO FF ME FREE LIKE DETA HA 220 MAST HA\n\n"
    "https://t.me/Likeandcc8_bot?start=7161571409"
)

DEFAULT_OUTREACH_INCOMING_REPLY = (
    "Bhai link par click karke start karo, free likes mil jayenge! 🔥"
)

DEFAULT_PERSONAL_AUTO_DM = (
    "Hello! Abhi busy hoon, thodi der mein reply karta hoon. 👍"
)

DEFAULT_GROUP_REPLY_MESSAGE = (
    "Bhai DM check karo, message bhej diya hai!"
)

CONFIG_FILE = os.getenv("CONFIG_FILE", "bot_config.json")
SAVED_IDS_FILE = os.getenv("SAVED_IDS_FILE", "username_ids.json")
SENT_FILE = os.getenv("SENT_FILE", "sent_users.json")
SKIPPED_FILE = os.getenv("SKIPPED_FILE", "skipped_users.json")
ACCOUNTS_FILE = os.getenv("ACCOUNTS_FILE", "added_accounts.json")
USERS_DATA_FILE = os.getenv("USERS_DATA_FILE", "users_isolated_data.json")
TIME_TASKS_FILE = os.getenv("TIME_TASKS_FILE", "scheduled_time_tasks.json")
BOT_MSG_TASKS_FILE = os.getenv("BOT_MSG_TASKS_FILE", "bot_message_tasks.json")

DEFAULT_USER_PROFILE = {
    "groups": ["@FreeFireLikes69", "@noobnation69"],
    "min_delay": 75,
    "max_delay": 150,
    "group_delete_seconds": 10,
    "daily_limit": 20,
    "group_reply_daily_limit": 20,
    "paused": False,
    "today_date": datetime.now().strftime("%Y-%m-%d"),
    "today_sent": 0,
    "today_dm_sent": 0,
    "today_group_sent": 0,
    "today_attempts": 0,
    "today_by_group": {},
    "custom_dm_message": DEFAULT_DM_MESSAGE,
    "outreach_dm_reply_message": DEFAULT_OUTREACH_INCOMING_REPLY,
    "outreach_dm_reply_enabled": True,
    "personal_auto_dm_message": DEFAULT_PERSONAL_AUTO_DM,
    "personal_auto_dm_enabled": True,
    "auto_dm_account": {},
    "group_reply_message": DEFAULT_GROUP_REPLY_MESSAGE,
    "dm_reply_account_phone": "",
}


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default


def save_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# Legacy global config migration support + Multi-User Isolated Data
legacy_config = load_json(CONFIG_FILE, {})
users_data = load_json(USERS_DATA_FILE, {})
if not isinstance(users_data, dict):
    users_data = {}


def make_fresh_user_profile(seed: dict = None) -> dict:
    prof = json.loads(json.dumps(DEFAULT_USER_PROFILE))
    if isinstance(seed, dict):
        for k, v in seed.items():
            if k in prof:
                prof[k] = v
    prof["daily_limit"] = max(1, int(prof.get("daily_limit", 20) or 20))
    prof["group_reply_daily_limit"] = max(1, int(prof.get("group_reply_daily_limit", 20) or 20))
    prof["group_delete_seconds"] = max(0, int(prof.get("group_delete_seconds", 10) or 10))
    if not (prof.get("custom_dm_message") or "").strip():
        prof["custom_dm_message"] = DEFAULT_DM_MESSAGE
    if not (prof.get("outreach_dm_reply_message") or "").strip():
        prof["outreach_dm_reply_message"] = DEFAULT_OUTREACH_INCOMING_REPLY
    if not (prof.get("personal_auto_dm_message") or "").strip():
        prof["personal_auto_dm_message"] = DEFAULT_PERSONAL_AUTO_DM
    if not (prof.get("group_reply_message") or "").strip():
        prof["group_reply_message"] = DEFAULT_GROUP_REPLY_MESSAGE
    if not isinstance(prof.get("auto_dm_account"), dict):
        prof["auto_dm_account"] = {}
    if not isinstance(prof.get("groups"), list) or not prof["groups"]:
        prof["groups"] = ["@FreeFireLikes69", "@noobnation69"]
    return prof


def get_user_profile(uid: int) -> dict:
    uid_str = str(uid)
    if uid_str not in users_data or not isinstance(users_data[uid_str], dict):
        seed = legacy_config if uid == ADMIN_CHAT_ID and legacy_config else None
        users_data[uid_str] = make_fresh_user_profile(seed)
        save_json(USERS_DATA_FILE, users_data)
    else:
        prof = users_data[uid_str]
        for k, v in DEFAULT_USER_PROFILE.items():
            prof.setdefault(k, json.loads(json.dumps(v)))
    return users_data[uid_str]


def save_all_users_data():
    save_json(USERS_DATA_FILE, users_data)


# Ensure admin profile exists
get_user_profile(ADMIN_CHAT_ID)

saved_username_ids = load_json(SAVED_IDS_FILE, [])
if not isinstance(saved_username_ids, list):
    saved_username_ids = []
save_json(SAVED_IDS_FILE, saved_username_ids)

sent_users_raw = load_json(SENT_FILE, [])
sent_users = set(sent_users_raw) if isinstance(sent_users_raw, list) else set()
save_json(SENT_FILE, list(sent_users))

skipped_users_raw = load_json(SKIPPED_FILE, [])
skipped_users = set(skipped_users_raw) if isinstance(skipped_users_raw, list) else set()
save_json(SKIPPED_FILE, list(skipped_users))

added_accounts = load_json(ACCOUNTS_FILE, [])
if not isinstance(added_accounts, list):
    added_accounts = []
for rec in added_accounts:
    rec.setdefault("owner_id", ADMIN_CHAT_ID)
    rec.setdefault("owner_name", "Admin" if rec.get("owner_id") == ADMIN_CHAT_ID else str(rec.get("owner_id")))
save_json(ACCOUNTS_FILE, added_accounts)

scheduled_time_tasks = load_json(TIME_TASKS_FILE, [])
if not isinstance(scheduled_time_tasks, list):
    scheduled_time_tasks = []
save_json(TIME_TASKS_FILE, scheduled_time_tasks)

bot_message_tasks = load_json(BOT_MSG_TASKS_FILE, [])
if not isinstance(bot_message_tasks, list):
    bot_message_tasks = []
save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)

log_session_name = os.getenv("LOG_SESSION_NAME", "log_bot_session")
client_kwargs = {
    "connection_retries": 10,
    "retry_delay": 4,
    "timeout": 20,
    "auto_reconnect": True,
}
log_bot = TelegramClient(log_session_name, api_id, api_hash, **client_kwargs)

dm_queue = asyncio.Queue()
queued_msg_keys = set()  # (owner_id, chat_id, msg_id) — har message queue hoga

replied_outreach_dm_keys = set()
replied_personal_dm_keys = set()
processed_bot_msg_ids = set()
last_user_action_ts = {}
processed_group_msg_keys = set()  # (owner_id, chat_id, msg_id)
attached_client_phones = set()
worker_started = False
time_scheduler_started = False
bot_msg_scheduler_started = False

# active_clients[phone] = {"client": TelegramClient, "phone": str, "label": str, "owner_id": int, "owner_name": str}
active_clients = {}
# personal_dm_clients[owner_id] = {"client": TelegramClient, "phone": str, "label": str}
personal_dm_clients = {}
# time_data_clients[phone] = {"client": TelegramClient, "phone": str, "label": str, "owner_id": int}
time_data_clients = {}
# bot_msg_clients[phone] = {"client": TelegramClient, "phone": str, "label": str, "owner_id": int}
bot_msg_clients = {}

pending_logins = {}
wizard_states = {}

live_task_state = {
    "active_user": None,
    "active_uid": None,
    "active_group": None,
    "active_account": None,
    "active_owner": None,
    "eta_timestamp": 0.0,
    "total_delay": 0,
    "last_event": "𝗕𝗼𝘁 𝘀𝘁𝗮𝗿𝘁 𝗵𝗼 𝗿𝗮𝗵𝗮 𝗵𝗮𝗶...",
    "last_updated": datetime.now().strftime("%H:%M:%S"),
}


def set_live_status(
    last_event: str,
    active_user: str = None,
    active_uid=None,
    active_group: str = None,
    active_account: str = None,
    active_owner: int = None,
    eta_timestamp: float = 0.0,
    total_delay: int = 0,
):
    live_task_state["last_event"] = last_event
    live_task_state["active_user"] = active_user
    live_task_state["active_uid"] = active_uid
    live_task_state["active_group"] = active_group
    live_task_state["active_account"] = active_account
    live_task_state["active_owner"] = active_owner
    live_task_state["eta_timestamp"] = eta_timestamp
    live_task_state["total_delay"] = total_delay
    live_task_state["last_updated"] = datetime.now().strftime("%H:%M:%S")


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"OK - VIP Multi-User Bot Running")

    def log_message(self, format, *args):
        return


def start_health_server():
    if not ENABLE_HEALTH_SERVER:
        return
    try:
        server = ThreadingHTTPServer(("0.0.0.0", PORT), HealthHandler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        print(f"[Health] HTTP server listening on port {PORT}")
    except Exception as e:
        print(f"[Health] Could not start HTTP server: {e}")


def is_admin_user(uid: int) -> bool:
    return int(uid) == int(ADMIN_CHAT_ID)


def is_non_contact_limit_error(err: Exception) -> bool:
    msg = str(err).lower()
    return (
        isinstance(err, PeerFloodError)
        or "account is limited" in msg
        or "spam-reported" in msg
        or "cannot message non-contacts" in msg
        or "peer_flood" in msg
    )


def refresh_daily_counter(uid: int):
    prof = get_user_profile(uid)
    today = datetime.now().strftime("%Y-%m-%d")
    if prof.get("today_date") != today:
        prof["today_date"] = today
        prof["today_sent"] = 0
        prof["today_dm_sent"] = 0
        prof["today_group_sent"] = 0
        prof["today_attempts"] = 0
        prof["today_by_group"] = {}
        save_all_users_data()
    else:
        prof.setdefault("today_dm_sent", 0)
        prof.setdefault("today_group_sent", 0)
        if not isinstance(prof.get("today_by_group"), dict):
            prof["today_by_group"] = {}


def record_delivery_stats(owner_id: int, group_label: str, dm_ok: bool, group_reply_ok: bool):
    refresh_daily_counter(owner_id)
    prof = get_user_profile(owner_id)
    prof["today_attempts"] = int(prof.get("today_attempts", 0)) + 1
    if dm_ok:
        prof["today_dm_sent"] = int(prof.get("today_dm_sent", 0)) + 1
    if group_reply_ok:
        prof["today_group_sent"] = int(prof.get("today_group_sent", 0)) + 1
    if dm_ok or group_reply_ok:
        prof["today_sent"] = int(prof.get("today_sent", 0)) + 1
        by_grp = prof.setdefault("today_by_group", {})
        by_grp[group_label] = int(by_grp.get(group_label, 0)) + 1
    save_all_users_data()


def format_group_breakdown(uid: int) -> str:
    prof = get_user_profile(uid)
    by_grp = prof.get("today_by_group", {})
    if not by_grp:
        return "  • 𝗔𝗮𝗷 𝗮𝗯𝗵𝗶 𝗸𝗶𝘀𝗶 𝗴𝗿𝗼𝘂𝗽 𝘀𝗲 𝗱𝗲𝗹𝗶𝘃𝗲𝗿𝘆 𝗻𝗮𝗵𝗶 𝗵𝘂𝗶"
    return "\n".join([f"  • <code>{grp}</code>: <b>{cnt}</b>" for grp, cnt in by_grp.items()])


def parse_chat_target(raw: str):
    raw = raw.strip()
    if "t.me/" in raw:
        raw = raw.split("t.me/", 1)[1].split("/", 1)[0].split("?", 1)[0].strip()
    if raw.lstrip("-").isdigit():
        return int(raw)
    if not raw.startswith("@"):
        return "@" + raw
    return raw


async def send_log_to_user(target_uid: int, text: str, also_print: bool = True):
    if also_print:
        clean_console = text.replace("<b>", "").replace("</b>", "").replace("<code>", "").replace("</code>", "")
        print(f"[User {target_uid}] {clean_console}")
    try:
        await log_bot.send_message(int(target_uid), text, parse_mode="html")
    except Exception as e:
        print(f"[Log Error -> {target_uid}] {e}")


def get_dm_message_text(uid: int) -> str:
    prof = get_user_profile(uid)
    custom = (prof.get("custom_dm_message") or "").strip()
    return custom if custom else DEFAULT_DM_MESSAGE


def get_outreach_dm_reply_text(uid: int) -> str:
    prof = get_user_profile(uid)
    txt = (prof.get("outreach_dm_reply_message") or "").strip()
    return txt if txt else DEFAULT_OUTREACH_INCOMING_REPLY


def get_personal_auto_dm_text(uid: int) -> str:
    prof = get_user_profile(uid)
    txt = (prof.get("personal_auto_dm_message") or "").strip()
    return txt if txt else DEFAULT_PERSONAL_AUTO_DM


def get_group_reply_text(uid: int) -> str:
    prof = get_user_profile(uid)
    txt = (prof.get("group_reply_message") or "").strip()
    return txt if txt else DEFAULT_GROUP_REPLY_MESSAGE


def get_delete_timer_seconds(uid: int) -> int:
    prof = get_user_profile(uid)
    try:
        return max(0, int(prof.get("group_delete_seconds", 10)))
    except Exception:
        return 10


def record_username_id(owner_id: int, uid: int, username: str, name: str, group_label: str):
    if not username or not username.startswith("@"):
        return
    for item in saved_username_ids:
        if item.get("owner_id", ADMIN_CHAT_ID) == owner_id and (
            item.get("id") == uid or item.get("username", "").lower() == username.lower()
        ):
            return
    saved_username_ids.append({
        "owner_id": owner_id,
        "id": uid,
        "username": username,
        "name": name,
        "group": group_label,
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    save_json(SAVED_IDS_FILE, saved_username_ids)


def get_owner_outreach_accounts(owner_id: int) -> list:
    return [rec for rec in added_accounts if int(rec.get("owner_id", ADMIN_CHAT_ID)) == int(owner_id)]


def get_owner_active_clients(owner_id: int) -> dict:
    return {
        p: info for p, info in active_clients.items()
        if int(info.get("owner_id", ADMIN_CHAT_ID)) == int(owner_id)
    }


def get_owner_saved_ids(owner_id: int) -> list:
    return [x for x in saved_username_ids if int(x.get("owner_id", ADMIN_CHAT_ID)) == int(owner_id)]


def get_owner_bot_msg_accounts(owner_id: int) -> list:
    """Returns unique logged-in accounts available for Bot Message feature for this owner."""
    seen = {}
    for rec in added_accounts:
        if int(rec.get("owner_id", ADMIN_CHAT_ID)) == int(owner_id) and rec.get("phone"):
            seen[rec["phone"]] = {
                "phone": rec["phone"],
                "session": rec.get("session", ""),
                "label": rec.get("label") or rec["phone"],
            }
    for task in bot_message_tasks:
        if int(task.get("owner_id", ADMIN_CHAT_ID)) == int(owner_id) and task.get("phone"):
            p = task["phone"]
            if p not in seen and task.get("session"):
                seen[p] = {
                    "phone": p,
                    "session": task.get("session", ""),
                    "label": task.get("account_label") or p,
                }
    for p, info in bot_msg_clients.items():
        if int(info.get("owner_id", ADMIN_CHAT_ID)) == int(owner_id) and p not in seen:
            try:
                sess = info["client"].session.save()
            except Exception:
                sess = ""
            seen[p] = {
                "phone": p,
                "session": sess,
                "label": info.get("label") or p,
            }
    return list(seen.values())


# Bottom Keyboard: Every user gets full VIP buttons + ⏰ Time Data + 🤖 Bot Message; Admin ALSO gets 🗂️ User Data
def bottom_ui_keyboard(uid: int):
    rows = [
        [Button.text("➕ 𝗔𝗱𝗱 𝗡𝘂𝗺𝗯𝗲𝗿", resize=True), Button.text("👥 𝗔𝗱𝗱 𝗚𝗿𝗼𝘂𝗽", resize=True)],
        [Button.text("✉️ 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠", resize=True), Button.text("💬 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗥𝗲𝗽𝗹𝘆", resize=True)],
        [Button.text("🤖 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠", resize=True), Button.text("📢 𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗠𝘀𝗴", resize=True)],
        [Button.text("🗑️ 𝗗𝗲𝗹𝗲𝘁𝗲 𝗧𝗶𝗺𝗲𝗿", resize=True), Button.text("⏱️ 𝗦𝗲𝗻𝗱 𝗧𝗶𝗺𝗲𝗿", resize=True)],
        [Button.text("🎯 𝗗𝗠 𝗟𝗶𝗺𝗶𝘁", resize=True), Button.text("📌 𝗥𝗲𝗽𝗹𝘆 𝗟𝗶𝗺𝗶𝘁", resize=True)],
        [Button.text("📣 𝗔𝗱𝗺𝗶𝗻 𝗠𝘀𝗴", resize=True), Button.text("📱 𝗔𝗰𝗰𝗼𝘂𝗻𝘁𝘀", resize=True)],
        [Button.text("⏰ 𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮", resize=True), Button.text("🤖 𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲", resize=True)],
        [Button.text("🆔 𝗦𝗮𝘃𝗲𝗱 𝗜𝗗𝘀", resize=True), Button.text("📊 𝗩𝗜𝗣 𝗦𝘁𝗮𝘁𝘂𝘀", resize=True)],
    ]
    if is_admin_user(uid):
        rows.append([Button.text("🗂️ 𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮", resize=True)])
    return rows


# ---------------- MULTI-ACCOUNT ISOLATED HANDLERS ----------------

async def attach_outreach_handlers(client: TelegramClient, phone: str, label: str, owner_id: int):
    guard_key = ("outreach", phone, owner_id)
    if guard_key in attached_client_phones:
        return
    attached_client_phones.add(guard_key)

    @client.on(events.NewMessage())
    async def _on_group_msg(event):
        if event.out or not event.is_group:
            return
        msg_dedup = (owner_id, event.chat_id, event.id)
        if msg_dedup in processed_group_msg_keys:
            return
        chat = await event.get_chat()
        if not is_watched_group(chat, owner_id):
            return
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False):
            return

        processed_group_msg_keys.add(msg_dedup)
        if len(processed_group_msg_keys) > 8000:
            processed_group_msg_keys.clear()

        uname = f"@{sender.username}" if getattr(sender, "username", None) else ""
        group_label = f"@{chat.username}" if getattr(chat, "username", None) else str(chat.id)
        if uname:
            record_username_id(owner_id, sender.id, uname, sender.first_name or "No Name", group_label)

        # Har message par group reply jayega (ek banda jitni baar bhi message kare!)
        if msg_dedup in queued_msg_keys:
            return
        queued_msg_keys.add(msg_dedup)
        user_info = {
            "owner_id": owner_id,
            "id": sender.id,
            "chat_id": event.chat_id,
            "message_id": event.id,
            "name": sender.first_name or "No Name",
            "username": uname or "No Username",
            "group": group_label,
        }
        await dm_queue.put(user_info)
        print(f"[Queued Owner={owner_id} via {label}] {user_info['name']} ({user_info['username']}) from {group_label}")

    @client.on(events.NewMessage(incoming=True))
    async def _on_outreach_private_dm(event):
        if not event.is_private or event.out:
            return
        prof = get_user_profile(owner_id)
        if not prof.get("outreach_dm_reply_enabled", True):
            return
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False):
            return
        key = ("outreach_dm", owner_id, phone, sender.id)
        if key in replied_outreach_dm_keys:
            return
        reply_txt = get_outreach_dm_reply_text(owner_id)
        if not reply_txt:
            return
        replied_outreach_dm_keys.add(key)
        try:
            await event.reply(reply_txt)
        except Exception as e:
            print(f"[Outreach DM Reply Error on {phone}] {e}")


async def attach_personal_auto_dm_handler(client: TelegramClient, phone: str, label: str, owner_id: int):
    guard_key = ("personal", phone, owner_id)
    if guard_key in attached_client_phones:
        return
    attached_client_phones.add(guard_key)

    @client.on(events.NewMessage(incoming=True))
    async def _on_personal_private_dm(event):
        if not event.is_private or event.out:
            return
        prof = get_user_profile(owner_id)
        if not prof.get("personal_auto_dm_enabled", True):
            return
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False):
            return
        key = ("personal_dm", owner_id, phone, sender.id)
        if key in replied_personal_dm_keys:
            return
        reply_txt = get_personal_auto_dm_text(owner_id)
        if not reply_txt:
            return
        replied_personal_dm_keys.add(key)
        try:
            await event.reply(reply_txt)
        except Exception as e:
            print(f"[Personal Auto DM Error on {phone}] {e}")


async def connect_stored_account(rec: dict):
    phone = rec.get("phone", "").strip()
    sess_str = rec.get("session", "").strip()
    owner_id = int(rec.get("owner_id", ADMIN_CHAT_ID))
    prof = get_user_profile(owner_id)
    personal_phone = (prof.get("auto_dm_account") or {}).get("phone", "").strip()
    if not phone or not sess_str:
        return None
    if personal_phone and phone == personal_phone:
        return None
    if phone in active_clients and active_clients[phone]["client"].is_connected():
        return active_clients[phone]["client"]
    client = TelegramClient(StringSession(sess_str), api_id, api_hash, **client_kwargs)
    await client.connect()
    if not await client.is_user_authorized():
        await client.disconnect()
        return None
    me = await client.get_me()
    uname = f"@{me.username}" if getattr(me, "username", None) else ""
    label = f"{getattr(me, 'first_name', '') or phone} {uname}".strip()
    rec["label"] = label
    active_clients[phone] = {
        "client": client,
        "phone": phone,
        "label": label,
        "owner_id": owner_id,
        "owner_name": rec.get("owner_name", str(owner_id)),
    }
    if not prof.get("dm_reply_account_phone"):
        prof["dm_reply_account_phone"] = phone
        save_all_users_data()
    await attach_outreach_handlers(client, phone, label, owner_id)
    return client


async def connect_personal_auto_dm_for_user(owner_id: int):
    prof = get_user_profile(owner_id)
    rec = prof.get("auto_dm_account") or {}
    phone = (rec.get("phone") or "").strip()
    sess_str = (rec.get("session") or "").strip()
    if not phone or not sess_str:
        personal_dm_clients.pop(owner_id, None)
        return None
    existing = personal_dm_clients.get(owner_id)
    if existing and existing.get("phone") == phone and existing["client"].is_connected():
        return existing["client"]
    client = TelegramClient(StringSession(sess_str), api_id, api_hash, **client_kwargs)
    await client.connect()
    if not await client.is_user_authorized():
        await client.disconnect()
        personal_dm_clients.pop(owner_id, None)
        return None
    me = await client.get_me()
    uname = f"@{me.username}" if getattr(me, "username", None) else ""
    label = f"{getattr(me, 'first_name', '') or phone} {uname}".strip()
    rec["label"] = label
    prof["auto_dm_account"] = rec
    save_all_users_data()
    personal_dm_clients[owner_id] = {"client": client, "phone": phone, "label": label}
    await attach_personal_auto_dm_handler(client, phone, label, owner_id)
    return client


async def load_all_stored_accounts():
    for rec in added_accounts:
        try:
            await connect_stored_account(rec)
        except Exception as e:
            print(f"[Account Load Error] {rec.get('phone')}: {e}")
    save_json(ACCOUNTS_FILE, added_accounts)

    for uid_str in list(users_data.keys()):
        try:
            await connect_personal_auto_dm_for_user(int(uid_str))
        except Exception as e:
            print(f"[Personal Auto DM Load Error User={uid_str}] {e}")

    for task in scheduled_time_tasks:
        if task.get("status") == "pending" and task.get("session") and task.get("phone"):
            p = task["phone"]
            if p not in time_data_clients and p not in active_clients:
                try:
                    c = TelegramClient(StringSession(task["session"]), api_id, api_hash, **client_kwargs)
                    await c.connect()
                    if await c.is_user_authorized():
                        time_data_clients[p] = {
                            "client": c,
                            "phone": p,
                            "label": task.get("account_label", p),
                            "owner_id": int(task.get("owner_id", ADMIN_CHAT_ID)),
                        }
                except Exception as e:
                    print(f"[TimeTask Client Load Error] {p}: {e}")

    for task in bot_message_tasks:
        if task.get("status") in ("active", "pending") and task.get("session") and task.get("phone"):
            p = task["phone"]
            if p not in bot_msg_clients and p not in active_clients:
                try:
                    c = TelegramClient(StringSession(task["session"]), api_id, api_hash, **client_kwargs)
                    await c.connect()
                    if await c.is_user_authorized():
                        bot_msg_clients[p] = {
                            "client": c,
                            "phone": p,
                            "label": task.get("account_label", p),
                            "owner_id": int(task.get("owner_id", ADMIN_CHAT_ID)),
                        }
                except Exception as e:
                    print(f"[BotMsg Client Load Error] {p}: {e}")


def normalize_phone_input(phone_str: str) -> str:
    phone_clean = "".join(ch for ch in phone_str.strip() if ch.isdigit() or ch == "+")
    if phone_clean.startswith("91") and len(phone_clean) == 12:
        phone_clean = "+" + phone_clean
    elif not phone_clean.startswith("+") and len(phone_clean) == 10:
        phone_clean = "+91" + phone_clean
    elif phone_clean and not phone_clean.startswith("+"):
        phone_clean = "+" + phone_clean
    return phone_clean


otp_locks = {}


async def start_number_otp(chat_id: int, phone_str: str, purpose: str = "outreach"):
    if chat_id not in otp_locks:
        otp_locks[chat_id] = asyncio.Lock()
    async with otp_locks[chat_id]:
        return await _start_number_otp_locked(chat_id, phone_str, purpose)


async def _start_number_otp_locked(chat_id: int, phone_str: str, purpose: str = "outreach"):
    phone_clean = normalize_phone_input(phone_str)

    old_sess = pending_logins.pop(chat_id, None)
    if old_sess and old_sess.get("client"):
        try:
            await old_sess["client"].disconnect()
        except Exception:
            pass

    temp_client = TelegramClient(StringSession(), api_id, api_hash, **client_kwargs)
    await temp_client.connect()
    try:
        sent_code = await temp_client.send_code_request(phone_clean)
    except Exception:
        try:
            await temp_client.disconnect()
        except Exception:
            pass
        raise

    pending_logins[chat_id] = {
        "client": temp_client,
        "phone": phone_clean,
        "phone_code_hash": sent_code.phone_code_hash,
        "purpose": purpose,
    }
    return phone_clean


async def finalize_account_login(
    chat_id: int,
    client: TelegramClient,
    phone_clean: str,
    purpose: str = "outreach",
    owner_name: str = "",
):
    global added_accounts
    me = await client.get_me()
    uname = f"@{me.username}" if getattr(me, "username", None) else ""
    label = f"{getattr(me, 'first_name', '') or phone_clean} {uname}".strip()
    session_str = client.session.save()
    prof = get_user_profile(chat_id)

    if purpose == "time_data":
        time_data_clients[phone_clean] = {
            "client": client,
            "phone": phone_clean,
            "label": label,
            "owner_id": chat_id,
        }
        pending_logins.pop(chat_id, None)
        return label, session_str

    if purpose == "bot_msg":
        bot_msg_clients[phone_clean] = {
            "client": client,
            "phone": phone_clean,
            "label": label,
            "owner_id": chat_id,
        }
        pending_logins.pop(chat_id, None)
        return label, session_str

    if purpose == "personal_auto_dm":
        if phone_clean in active_clients and int(active_clients[phone_clean].get("owner_id", 0)) == int(chat_id):
            try:
                await active_clients.pop(phone_clean)["client"].disconnect()
            except Exception:
                pass
        attached_client_phones.discard(("outreach", phone_clean, chat_id))
        added_accounts = [
            rec for rec in added_accounts
            if not (rec.get("phone") == phone_clean and int(rec.get("owner_id", ADMIN_CHAT_ID)) == int(chat_id))
        ]
        save_json(ACCOUNTS_FILE, added_accounts)

        old_info = personal_dm_clients.get(chat_id)
        if old_info and old_info.get("client"):
            attached_client_phones.discard(("personal", old_info.get("phone"), chat_id))
            try:
                await old_info["client"].disconnect()
            except Exception:
                pass

        prof["auto_dm_account"] = {
            "phone": phone_clean,
            "session": session_str,
            "label": label,
            "added_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        prof["personal_auto_dm_enabled"] = True
        save_all_users_data()
        personal_dm_clients[chat_id] = {"client": client, "phone": phone_clean, "label": label}
        await attach_personal_auto_dm_handler(client, phone_clean, label, chat_id)
        pending_logins.pop(chat_id, None)
        return label, session_str

    # Outreach Account (isolated to chat_id owner)
    updated = False
    for rec in added_accounts:
        if rec.get("phone") == phone_clean:
            rec["session"] = session_str
            rec["label"] = label
            rec["owner_id"] = int(chat_id)
            rec["owner_name"] = owner_name or rec.get("owner_name") or str(chat_id)
            updated = True
            break
    if not updated:
        added_accounts.append({
            "phone": phone_clean,
            "session": session_str,
            "label": label,
            "owner_id": int(chat_id),
            "owner_name": owner_name or str(chat_id),
            "added_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    save_json(ACCOUNTS_FILE, added_accounts)

    if phone_clean in active_clients:
        old_owner = active_clients[phone_clean].get("owner_id", ADMIN_CHAT_ID)
        attached_client_phones.discard(("outreach", phone_clean, old_owner))
        try:
            await active_clients[phone_clean]["client"].disconnect()
        except Exception:
            pass

    active_clients[phone_clean] = {
        "client": client,
        "phone": phone_clean,
        "label": label,
        "owner_id": int(chat_id),
        "owner_name": owner_name or str(chat_id),
    }
    if not prof.get("dm_reply_account_phone"):
        prof["dm_reply_account_phone"] = phone_clean
        save_all_users_data()
    await attach_outreach_handlers(client, phone_clean, label, int(chat_id))
    pending_logins.pop(chat_id, None)
    return label, session_str


async def broadcast_admin_message_for_user(uid: int, msg_text: str):
    prof = get_user_profile(uid)
    user_clients = get_owner_active_clients(uid)
    sent_groups = 0
    for grp in prof.get("groups", []):
        target = parse_chat_target(str(grp))
        sent_ok = False
        for acc in user_clients.values():
            try:
                await acc["client"].send_message(target, msg_text)
                sent_groups += 1
                sent_ok = True
                break
            except Exception:
                continue
        if not sent_ok and is_admin_user(uid):
            try:
                await log_bot.send_message(target, msg_text)
                sent_groups += 1
            except Exception:
                pass
    return sent_groups


async def delete_group_reply_after_delay(client_obj: TelegramClient, chat_target, msg_id: int, delay_sec: int):
    if not msg_id or delay_sec <= 0:
        return
    await asyncio.sleep(delay_sec)
    try:
        await client_obj.delete_messages(chat_target, [msg_id])
        print(f"[Auto-Delete] Deleted group reply msg_id={msg_id} after {delay_sec}s")
    except Exception as e:
        print(f"[Auto-Delete Error] msg_id={msg_id}: {e}")


# ---------------- TIME PARSING & SCHEDULED TIME DATA WORKER ----------------

def parse_scheduled_datetime(raw: str):
    """
    Supports:
    - HH:MM or HH:MM:SS (24-hour, e.g. 14:30 or 22:15:00 — schedules today or tomorrow if passed)
    - HH:MM AM/PM (e.g. 09:30 PM, 7:15 am)
    - YYYY-MM-DD HH:MM or DD-MM-YYYY HH:MM
    - Relative minutes/seconds/hours: e.g. 10m, 5m, 30s, 2h
    """
    txt = raw.strip()
    now = datetime.now()
    low = txt.lower()

    if low.endswith("m") and low[:-1].strip().isdigit():
        mins = int(low[:-1].strip())
        if mins >= 1:
            return now + timedelta(minutes=mins)
    if low.endswith("s") and low[:-1].strip().isdigit():
        secs = int(low[:-1].strip())
        if secs >= 5:
            return now + timedelta(seconds=secs)
    if low.endswith("h") and low[:-1].strip().isdigit():
        hrs = int(low[:-1].strip())
        if hrs >= 1:
            return now + timedelta(hours=hrs)

    formats_with_date = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d %I:%M %p",
        "%d-%m-%Y %I:%M %p",
    ]
    for fmt in formats_with_date:
        try:
            dt = datetime.strptime(txt.upper(), fmt)
            return dt
        except ValueError:
            continue

    formats_time_only = [
        "%H:%M",
        "%H:%M:%S",
        "%I:%M %p",
        "%I:%M%p",
        "%I:%M:%S %p",
    ]
    for fmt in formats_time_only:
        try:
            t_parsed = datetime.strptime(txt.upper(), fmt)
            dt = now.replace(hour=t_parsed.hour, minute=t_parsed.minute, second=t_parsed.second, microsecond=0)
            if dt <= now:
                dt = dt + timedelta(days=1)
            return dt
        except ValueError:
            continue

    return None


def parse_bot_msg_time_spec(raw: str):
    """
    Returns (run_dt, repeat_seconds, mode_label):
    - '10m', '5m', '30s', '2h' -> repeating interval every X seconds
    - '14:30', '09:45 PM', '2026-12-30 18:00' -> one-time exact datetime
    """
    txt = raw.strip()
    low = txt.lower()
    now = datetime.now()

    if low.endswith("m") and low[:-1].strip().isdigit():
        mins = int(low[:-1].strip())
        if mins >= 1:
            sec = mins * 60
            return now + timedelta(seconds=sec), sec, f"Every {mins}m"
    if low.endswith("s") and low[:-1].strip().isdigit():
        secs = int(low[:-1].strip())
        if secs >= 5:
            return now + timedelta(seconds=secs), secs, f"Every {secs}s"
    if low.endswith("h") and low[:-1].strip().isdigit():
        hrs = int(low[:-1].strip())
        if hrs >= 1:
            sec = hrs * 3600
            return now + timedelta(seconds=sec), sec, f"Every {hrs}h"

    dt = parse_scheduled_datetime(txt)
    if dt:
        return dt, 0, f"Once @ {dt.strftime('%d-%m %H:%M')}"
    return None, 0, ""


async def execute_scheduled_time_task(task: dict):
    phone = task.get("phone", "")
    sess_str = task.get("session", "")
    group_raw = task.get("group", "")
    msg_text = task.get("message", "")
    owner_id = int(task.get("owner_id", ADMIN_CHAT_ID))
    target = parse_chat_target(str(group_raw))

    client_obj = None
    temp_created = False

    if phone in active_clients and active_clients[phone]["client"].is_connected():
        client_obj = active_clients[phone]["client"]
    elif phone in time_data_clients and time_data_clients[phone]["client"].is_connected():
        client_obj = time_data_clients[phone]["client"]
    elif sess_str:
        client_obj = TelegramClient(StringSession(sess_str), api_id, api_hash, **client_kwargs)
        await client_obj.connect()
        temp_created = True

    if not client_obj:
        task["status"] = "failed"
        task["error"] = "Client unavailable"
        save_json(TIME_TASKS_FILE, scheduled_time_tasks)
        await send_log_to_user(
            owner_id,
            f"❌ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝗙𝗮𝗶𝗹𝗲𝗱!</b>\n• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{task.get('account_label', phone)}</code>\n• <b>𝗚𝗿𝗼𝘂𝗽:</b> <code>{group_raw}</code>\n• <b>𝗥𝗲𝗮𝘀𝗼𝗻:</b> Session expired/disconnected",
        )
        return

    try:
        if not await client_obj.is_user_authorized():
            raise RuntimeError("Account not authorized")
        await client_obj.send_message(target, msg_text)
        task["status"] = "sent"
        task["sent_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_json(TIME_TASKS_FILE, scheduled_time_tasks)
        await send_log_to_user(
            owner_id,
            f"✅ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗦𝗲𝗻𝘁!</b>\n"
            f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{task.get('account_label', phone)}</code>\n"
            f"• <b>𝗚𝗿𝗼𝘂𝗽:</b> <code>{group_raw}</code>\n"
            f"• <b>𝗧𝗶𝗺𝗲:</b> <code>{task.get('run_at')}</code>\n"
            f"• <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲:</b> <code>{msg_text[:200]}</code>",
        )
    except Exception as e:
        task["status"] = "failed"
        task["error"] = str(e)[:120]
        save_json(TIME_TASKS_FILE, scheduled_time_tasks)
        await send_log_to_user(
            owner_id,
            f"❌ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝗦𝗲𝗻𝗱 𝗘𝗿𝗿𝗼𝗿:</b>\n"
            f"• <b>𝗚𝗿𝗼𝘂𝗽:</b> <code>{group_raw}</code>\n"
            f"• <b>𝗘𝗿𝗿𝗼𝗿:</b> <code>{str(e)[:120]}</code>",
        )
    finally:
        if temp_created:
            try:
                await client_obj.disconnect()
            except Exception:
                pass


async def time_data_scheduler_loop():
    while True:
        try:
            now_ts = datetime.now().timestamp()
            due_tasks = [
                t for t in scheduled_time_tasks
                if t.get("status") == "pending" and float(t.get("run_ts", 0)) <= now_ts
            ]
            for task in due_tasks:
                task["status"] = "running"
                save_json(TIME_TASKS_FILE, scheduled_time_tasks)
                asyncio.create_task(execute_scheduled_time_task(task))
        except Exception as e:
            print(f"[Time Scheduler Loop Error] {e}")
        await asyncio.sleep(2)


# ---------------- BOT MESSAGE SCHEDULER WORKER ----------------

async def execute_bot_message_task(task: dict):
    phone = task.get("phone", "")
    sess_str = task.get("session", "")
    bot_raw = task.get("bot_username", "")
    msg_text = task.get("message", "")
    owner_id = int(task.get("owner_id", ADMIN_CHAT_ID))
    repeat_sec = int(task.get("repeat_sec", 0) or 0)
    target = parse_chat_target(str(bot_raw))

    client_obj = None
    temp_created = False

    if phone in active_clients and active_clients[phone]["client"].is_connected():
        client_obj = active_clients[phone]["client"]
    elif phone in bot_msg_clients and bot_msg_clients[phone]["client"].is_connected():
        client_obj = bot_msg_clients[phone]["client"]
    elif phone in time_data_clients and time_data_clients[phone]["client"].is_connected():
        client_obj = time_data_clients[phone]["client"]
    elif sess_str:
        client_obj = TelegramClient(StringSession(sess_str), api_id, api_hash, **client_kwargs)
        await client_obj.connect()
        temp_created = True

    if not client_obj:
        task["status"] = "failed"
        task["last_error"] = "Client unavailable"
        save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)
        await send_log_to_user(
            owner_id,
            f"❌ <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗙𝗮𝗶𝗹𝗲𝗱!</b>\n• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{task.get('account_label', phone)}</code>\n• <b>𝗕𝗼𝘁:</b> <code>{bot_raw}</code>\n• <b>𝗥𝗲𝗮𝘀𝗼𝗻:</b> Session expired/disconnected",
        )
        return

    try:
        if not await client_obj.is_user_authorized():
            raise RuntimeError("Account not authorized")
        await client_obj.send_message(target, msg_text)
        now_dt = datetime.now()
        task["sent_count"] = int(task.get("sent_count", 0)) + 1
        task["last_sent_at"] = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        task["last_error"] = ""

        if repeat_sec > 0:
            next_dt = now_dt + timedelta(seconds=repeat_sec)
            task["next_run_ts"] = next_dt.timestamp()
            task["next_run_at"] = next_dt.strftime("%Y-%m-%d %H:%M:%S")
            task["status"] = "active"
            next_info = f"Next: <code>{task['next_run_at']}</code>"
        else:
            task["status"] = "sent"
            next_info = "One-time Done ✅"

        save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)
        await send_log_to_user(
            owner_id,
            f"🤖 <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗦𝗲𝗻𝘁! (#{task['sent_count']})</b>\n"
            f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{task.get('account_label', phone)}</code>\n"
            f"• <b>𝗕𝗼𝘁:</b> <code>{bot_raw}</code>\n"
            f"• <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲:</b> <code>{msg_text[:200]}</code>\n"
            f"• <b>𝗦𝘁𝗮𝘁𝘂𝘀:</b> {next_info}",
        )
    except Exception as e:
        task["last_error"] = str(e)[:120]
        if repeat_sec > 0:
            retry_dt = datetime.now() + timedelta(seconds=max(30, min(repeat_sec, 120)))
            task["next_run_ts"] = retry_dt.timestamp()
            task["next_run_at"] = retry_dt.strftime("%Y-%m-%d %H:%M:%S")
            task["status"] = "active"
        else:
            task["status"] = "failed"
        save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)
        await send_log_to_user(
            owner_id,
            f"❌ <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗘𝗿𝗿𝗼𝗿:</b>\n"
            f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{task.get('account_label', phone)}</code>\n"
            f"• <b>𝗕𝗼𝘁:</b> <code>{bot_raw}</code>\n"
            f"• <b>𝗘𝗿𝗿𝗼𝗿:</b> <code>{str(e)[:120]}</code>",
        )
    finally:
        if temp_created:
            try:
                await client_obj.disconnect()
            except Exception:
                pass


async def bot_msg_scheduler_loop():
    while True:
        try:
            now_ts = datetime.now().timestamp()
            due_tasks = [
                t for t in bot_message_tasks
                if t.get("status") == "active" and float(t.get("next_run_ts", 0)) <= now_ts
            ]
            for task in due_tasks:
                task["status"] = "running"
                save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)
                asyncio.create_task(execute_bot_message_task(task))
        except Exception as e:
            print(f"[BotMsg Scheduler Loop Error] {e}")
        await asyncio.sleep(2)


# ---------------- CLASSIC VIP UI PANELS (PER-USER ISOLATED) ----------------

def build_vip_dashboard_text(uid: int) -> str:
    prof = get_user_profile(uid)
    user_accs = get_owner_outreach_accounts(uid)
    user_active = get_owner_active_clients(uid)
    dm_lim = int(prof.get("daily_limit", 20))
    grp_lim = int(prof.get("group_reply_daily_limit", 20))
    del_sec = get_delete_timer_seconds(uid)
    del_txt = f"{del_sec}s" if del_sec > 0 else "OFF"
    out_rep_st = "🟢 ON" if prof.get("outreach_dm_reply_enabled", True) else "🔴 OFF"
    per_rep_st = "🟢 ON" if prof.get("personal_auto_dm_enabled", True) else "🔴 OFF"

    auto_dm_rec = prof.get("auto_dm_account") or {}
    p_info = personal_dm_clients.get(uid)
    if p_info:
        personal_line = f"🟢 <code>{p_info['label']}</code> ({per_rep_st})"
    elif auto_dm_rec.get("phone"):
        personal_line = f"⚪ <code>{auto_dm_rec.get('label') or auto_dm_rec.get('phone')}</code>"
    else:
        personal_line = "🔴 𝗡𝗼𝘁 𝗦𝗲𝘁"

    pending_timers = len([t for t in scheduled_time_tasks if int(t.get("owner_id", ADMIN_CHAT_ID)) == int(uid) and t.get("status") == "pending"])
    active_bot_msgs = len([t for t in bot_message_tasks if int(t.get("owner_id", ADMIN_CHAT_ID)) == int(uid) and t.get("status") == "active"])
    role_badge = "👑 𝗔𝗗𝗠𝗜𝗡 𝗩𝗜𝗣 𝗣𝗔𝗡𝗘𝗟" if is_admin_user(uid) else "💎 𝗨𝗦𝗘𝗥 𝗩𝗜𝗣 𝗣𝗔𝗡𝗘𝗟"

    return (
        f"╔══════════════════════════╗\n"
        f"     {role_badge}\n"
        f"╚══════════════════════════╝\n"
        f"┌ 📡 <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗜𝗗𝘀:</b> <b>{len(user_active)}</b>/{len(user_accs)} 𝗔𝗰𝘁𝗶𝘃𝗲\n"
        f"├ 💬 <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠 𝗥𝗲𝗽𝗹𝘆:</b> {out_rep_st}\n"
        f"├ 🤖 <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠:</b> {personal_line}\n"
        f"├ 👥 <b>𝗪𝗮𝘁𝗰𝗵𝗲𝗱 𝗚𝗿𝗼𝘂𝗽𝘀:</b> <b>{len(prof['groups'])}</b> 𝗚𝗿𝗼𝘂𝗽𝘀\n"
        f"├ 🎯 <b>𝗗𝗮𝗶𝗹𝘆 𝗟𝗶𝗺𝗶𝘁𝘀:</b> 𝗗𝗠 <b>{dm_lim}</b> | 𝗥𝗲𝗽𝗹𝘆 <b>{grp_lim}</b>\n"
        f"├ ⏱️ <b>𝗦𝗲𝗻𝗱 𝗧𝗶𝗺𝗲𝗿:</b> <b>{prof['min_delay']}s – {prof['max_delay']}s</b>\n"
        f"├ 🗑️ <b>𝗗𝗲𝗹𝗲𝘁𝗲 𝗧𝗶𝗺𝗲𝗿:</b> <b>{del_txt}</b>\n"
        f"├ ⏰ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝗧𝗮𝘀𝗸𝘀:</b> <b>{pending_timers}</b> 𝗣𝗲𝗻𝗱𝗶𝗻𝗴\n"
        f"└ 🤖 <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗧𝗮𝘀𝗸𝘀:</b> <b>{active_bot_msgs}</b> 𝗔𝗰𝘁𝗶𝘃𝗲\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>𝗡𝗶𝗰𝗵𝗲 𝗸𝗲 𝗩𝗜𝗣 𝗯𝘂𝘁𝘁𝗼𝗻𝘀 𝘀𝗲 𝗮𝗽𝗻𝗮 𝗮𝗹𝗮𝗴 𝘀𝗲𝘁𝘂𝗽 𝗰𝗼𝗻𝘁𝗿𝗼𝗹 𝗸𝗮𝗿𝗲𝗶𝗻:</i>"
    )


async def show_outreach_dm_reply_panel(event, uid: int):
    prof = get_user_profile(uid)
    st = "🟢 ON" if prof.get("outreach_dm_reply_enabled", True) else "🔴 OFF"
    curr_msg = get_outreach_dm_reply_text(uid)
    btns = [
        [Button.inline("✏️ 𝗦𝗲𝘁 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠 𝗥𝗲𝗽𝗹𝘆", b"outreach_rep_set")],
        [Button.inline(f"🔁 𝗧𝗼𝗴𝗴𝗹𝗲 ({st})", b"outreach_rep_toggle")],
    ]
    await event.reply(
        f"╔══════════════════════════╗\n"
        f"   💬 <b>𝗢𝗨𝗧𝗥𝗘𝗔𝗖𝗛 𝗜𝗗 𝗗𝗠 𝗥𝗘𝗣𝗹𝗬</b> 💬\n"
        f"╚══════════════════════════╝\n"
        f"• <b>𝗦𝘁𝗮𝘁𝘂𝘀:</b> {st}\n"
        f"• <b>𝗞𝗮𝗮𝗺:</b> 𝗝𝗮𝗯 𝗮𝗮𝗽𝗸𝗲 𝗴𝗿𝗼𝘂𝗽 𝘄𝗮𝗹𝗲 𝗜𝗗 (➕ 𝗔𝗱𝗱 𝗡𝘂𝗺𝗯𝗲𝗿) 𝗽𝗮𝗿 𝗸𝗼𝗶 𝘂𝘀𝗲𝗿 𝗗𝗠 𝗸𝗮𝗿𝗲𝗴𝗮, 𝘁𝗼𝗵 𝘆𝗲 𝗮𝗹𝗮𝗴 𝗿𝗲𝗽𝗹𝘆 𝗷𝗮𝘆𝗲𝗴𝗮:\n\n"
        f"📩 <b>𝗦𝗮𝘃𝗲𝗱 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗥𝗲𝗽𝗹𝘆:</b>\n"
        f"<code>{curr_msg}</code>",
        parse_mode="html",
        buttons=btns,
    )


async def show_personal_auto_dm_panel(event, uid: int):
    prof = get_user_profile(uid)
    auto_dm_rec = prof.get("auto_dm_account") or {}
    p_info = personal_dm_clients.get(uid)
    if p_info:
        acc_status = f"🟢 <code>{p_info['label']}</code> (𝗔𝗰𝘁𝗶𝘃𝗲 — 𝗗𝗠 𝗢𝗻𝗹𝘆)"
    elif auto_dm_rec.get("phone"):
        acc_status = f"⚪ <code>{auto_dm_rec.get('label') or auto_dm_rec.get('phone')}</code> (𝗢𝗳𝗳𝗹𝗶𝗻𝗲)"
    else:
        acc_status = "🔴 𝗞𝗼𝗶 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗜𝗗 𝗹𝗼𝗴𝗶𝗻 𝗻𝗮𝗵𝗶 𝗵𝗮𝗶"

    st = "🟢 ON" if prof.get("personal_auto_dm_enabled", True) else "🔴 OFF"
    curr_msg = get_personal_auto_dm_text(uid)
    btns = [
        [Button.inline("📲 𝗟𝗼𝗴𝗶𝗻 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗜𝗗 (𝗢𝗧𝗣)", b"personal_dm_login")],
        [Button.inline("✏️ 𝗦𝗲𝘁 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗠𝘀𝗴", b"personal_dm_set")],
        [Button.inline(f"🔁 𝗧𝗼𝗴𝗴𝗹𝗲 ({st})", b"personal_dm_toggle")],
    ]
    await event.reply(
        f"╔══════════════════════════╗\n"
        f"   🤖 <b>𝗣𝗘𝗥𝗦𝗢𝗡𝗔𝗟 𝗔𝗨𝗧𝗢 𝗗𝗠 𝗜𝗗</b> 🤖\n"
        f"╚══════════════════════════╝\n"
        f"• <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗜𝗗:</b> {acc_status}\n"
        f"• <b>𝗦𝘁𝗮𝘁𝘂𝘀:</b> {st}\n"
        f"• <b>𝗞𝗮𝗮𝗺:</b> 𝗜𝘀 𝗜𝗗 𝘀𝗲 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗸𝗼𝗶 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗻𝗮𝗵𝗶 𝗷𝗮𝘆𝗲𝗴𝗮 — 𝗷𝗮𝗯 𝗸𝗼𝗶 𝗶𝘀 𝗽𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗜𝗗 𝗽𝗮𝗿 𝗗𝗠 𝗸𝗮𝗿𝗲𝗴𝗮 𝘁𝗼𝗵 𝘀𝗶𝗿𝗳 𝘆𝗲 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗷𝗮𝘆𝗲𝗴𝗮:\n\n"
        f"📩 <b>𝗦𝗮𝘃𝗲𝗱 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠:</b>\n"
        f"<code>{curr_msg}</code>",
        parse_mode="html",
        buttons=btns,
    )


async def show_time_data_panel(event, uid: int):
    user_tasks = [t for t in scheduled_time_tasks if int(t.get("owner_id", ADMIN_CHAT_ID)) == int(uid)]
    pending = [t for t in user_tasks if t.get("status") == "pending"]
    lines = []
    if pending:
        lines.append("⏳ <b>𝗣𝗲𝗻𝗱𝗶𝗻𝗴 𝗦𝗰𝗵𝗲𝗱𝘂𝗹𝗲𝗱 𝗠𝗲𝘀𝘀𝗮𝗴𝗲𝘀:</b>")
        for idx, t in enumerate(pending[-10:], start=1):
            lines.append(
                f"  {idx}. <code>{t.get('account_label', t.get('phone'))}</code> ➡️ <code>{t.get('group')}</code> @ <b>{t.get('run_at')}</b>"
            )
    else:
        lines.append("⏳ <b>𝗣𝗲𝗻𝗱𝗶𝗻𝗴 𝗧𝗮𝘀𝗸𝘀:</b> 𝗞𝗼𝗶 𝗽𝗲𝗻𝗱𝗶𝗻𝗴 𝘁𝗮𝘀𝗸 𝗻𝗮𝗵𝗶 𝗵𝗮𝗶.")

    btns = [
        [Button.inline("➕ 𝗡𝗲𝘄 𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 (𝗡𝘂𝗺𝗯𝗲𝗿 ➡️ 𝗚𝗿𝗼𝘂𝗽 ➡️ 𝗧𝗶𝗺𝗲 ➡️ 𝗠𝘀𝗴)", b"timedata_start")],
    ]
    if pending:
        btns.append([Button.inline("🗑️ 𝗖𝗮𝗻𝗰𝗲𝗹 𝗔𝗹𝗹 𝗣𝗲𝗻𝗱𝗶𝗻𝗴 𝗧𝗶𝗺𝗲𝗿𝘀", b"timedata_clear")])

    await event.reply(
        f"╔══════════════════════════╗\n"
        f"      ⏰ <b>𝗧𝗜𝗠𝗘 𝗗𝗔𝗧𝗔 𝗦𝗖𝗛𝗘𝗗𝗨𝗟𝗘𝗥</b> ⏰\n"
        f"╚══════════════════════════╝\n"
        f"𝗜𝘀𝗺𝗲𝗶𝗻 𝗮𝗮𝗽 𝗻𝘂𝗺𝗯𝗲𝗿 𝗹𝗼𝗴𝗶𝗻 𝗸𝗮𝗿𝗸𝗲 𝗸𝗶𝘀𝗶 𝗯𝗵𝗶 𝗴𝗿𝗼𝘂𝗽 𝗜𝗗 𝗮𝘂𝗿 𝗲𝘅𝗮𝗰𝘁 𝘁𝗶𝗺𝗲 𝗽𝗮𝗿 𝗮𝘂𝘁𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝘀𝗲𝘁 𝗸𝗮𝗿 𝘀𝗮𝗸𝘁𝗲 𝗵𝗮𝗶𝗻:\n\n"
        + "\n".join(lines),
        parse_mode="html",
        buttons=btns,
    )


async def show_bot_message_panel(event, uid: int):
    user_tasks = [t for t in bot_message_tasks if int(t.get("owner_id", ADMIN_CHAT_ID)) == int(uid)]
    active_cnt = sum(1 for t in user_tasks if t.get("status") == "active")
    paused_cnt = sum(1 for t in user_tasks if t.get("status") == "paused")
    sent_cnt = sum(int(t.get("sent_count", 0)) for t in user_tasks)
    accs = get_owner_bot_msg_accounts(uid)

    btns = [
        [Button.inline("➕ 𝗔𝗱𝗱 𝗡𝗲𝘄 𝗡𝘂𝗺𝗯𝗲𝗿 (𝗟𝗼𝗴𝗶𝗻)", b"botmsg_new_phone")],
    ]
    # Show already logged-in numbers so user can add unlimited bots on the same number
    for idx, acc in enumerate(accs[:8]):
        lbl = acc.get("label") or acc.get("phone")
        btns.append([Button.inline(f"📱 𝗔𝗱𝗱 𝗕𝗼𝘁 𝗼𝗻 {lbl}", f"botmsg_pick:{idx}".encode())])

    btns.append([Button.inline(f"📊 𝗦𝘁𝗮𝘁𝘂𝘀 & 𝗠𝗮𝗻𝗮𝗴𝗲 ({len(user_tasks)})", b"botmsg_status")])

    lines = [
        f"┌ 📱 <b>𝗟𝗼𝗴𝗴𝗲𝗱 𝗡𝘂𝗺𝗯𝗲𝗿𝘀:</b> <b>{len(accs)}</b>",
        f"├ 🟢 <b>𝗔𝗰𝘁𝗶𝘃𝗲 𝗕𝗼𝘁𝘀:</b> <b>{active_cnt}</b> | ⏸️ <b>𝗣𝗮𝘂𝘀𝗲𝗱:</b> <b>{paused_cnt}</b>",
        f"└ 📤 <b>𝗧𝗼𝘁𝗮𝗹 𝗦𝗲𝗻𝘁:</b> <b>{sent_cnt}</b>",
    ]
    if user_tasks:
        lines.append("━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("🤖 <b>𝗥𝗲𝗰𝗲𝗻𝘁 𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗧𝗮𝘀𝗸𝘀:</b>")
        for idx, t in enumerate(user_tasks[-6:], start=1):
            st_icon = {"active": "🟢", "paused": "⏸️", "sent": "✅", "failed": "❌", "running": "🔄"}.get(t.get("status"), "⚪")
            lines.append(
                f"  {idx}. {st_icon} <code>{t.get('bot_username')}</code> | {t.get('mode_label', '')} | Sent: <b>{t.get('sent_count', 0)}</b>"
            )
            lines.append(
                f"      ↳ <code>{t.get('account_label', t.get('phone'))}</code> • Next: <code>{t.get('next_run_at', 'Done')}</code>"
            )

    await event.reply(
        f"╔══════════════════════════╗\n"
        f"     🤖 <b>𝗕𝗢𝗧 𝗠𝗘𝗦𝗦𝗔𝗚𝗘 𝗣𝗔𝗡𝗘𝗟</b> 🤖\n"
        f"╚══════════════════════════╝\n"
        f"<i>𝗘𝗸 𝗻𝘂𝗺𝗯𝗲𝗿 𝗽𝗮𝗿 𝗷𝗶𝘁𝗻𝗲 𝗰𝗵𝗮𝗵𝗼 𝘂𝘁𝗻𝗲 𝗯𝗼𝘁, 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗮𝘂𝗿 𝘁𝗶𝗺𝗲 𝘀𝗲𝘁 𝗸𝗮𝗿𝗼 — 𝗮𝘂𝗿 𝗻𝗮𝘆𝗲 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗶 𝗮𝗱𝗱 𝗸𝗮𝗿𝗼!</i>\n\n"
        + "\n".join(lines),
        parse_mode="html",
        buttons=btns,
    )


async def show_bot_message_status_panel(event, uid: int):
    user_tasks = [t for t in bot_message_tasks if int(t.get("owner_id", ADMIN_CHAT_ID)) == int(uid)]
    if not user_tasks:
        await event.reply(
            "📊 <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗦𝘁𝗮𝘁𝘂𝘀</b>\n𝗔𝗯𝗵𝗶 𝗸𝗼𝗶 𝗯𝗼𝘁 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝘁𝗮𝘀𝗸 𝘀𝗲𝘁 𝗻𝗮𝗵𝗶 𝗵𝗮𝗶.",
            parse_mode="html",
            buttons=[[Button.inline("🔙 𝗕𝗮𝗰𝗸", b"botmsg_back")]],
        )
        return

    lines = []
    btns = []
    for idx, t in enumerate(user_tasks[-10:]):
        tid = t.get("task_id", "")
        st = t.get("status", "active")
        st_icon = {"active": "🟢", "paused": "⏸️", "sent": "✅", "failed": "❌", "running": "🔄"}.get(st, "⚪")
        lines.append(
            f"{st_icon} <b>{t.get('bot_username')}</b> ({t.get('mode_label', '')})\n"
            f"   • <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{t.get('account_label', t.get('phone'))}</code>\n"
            f"   • <b>𝗠𝘀𝗴:</b> <code>{str(t.get('message', ''))[:40]}</code>\n"
            f"   • <b>𝗦𝗲𝗻𝘁:</b> <b>{t.get('sent_count', 0)}</b> | <b>𝗡𝗲𝘅𝘁:</b> <code>{t.get('next_run_at', '—')}</code>"
        )
        if st in ("active", "paused"):
            toggle_lbl = "⏸️ Pause" if st == "active" else "▶️ Resume"
            btns.append([
                Button.inline(f"{toggle_lbl} {t.get('bot_username')}", f"botmsg_tog:{tid}".encode()),
                Button.inline("🗑️ Del", f"botmsg_del:{tid}".encode()),
            ])
        else:
            btns.append([
                Button.inline(f"🗑️ Del {t.get('bot_username')}", f"botmsg_del:{tid}".encode()),
            ])

    btns.append([Button.inline("🔙 𝗕𝗮𝗰𝗸 𝘁𝗼 𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲", b"botmsg_back")])
    await event.reply(
        f"╔══════════════════════════╗\n"
        f"   📊 <b>𝗕𝗢𝗧 𝗠𝗘𝗦𝗦𝗔𝗚𝗘 𝗦𝗧𝗔𝗧𝗨𝗦 ({len(user_tasks)})</b> 📊\n"
        f"╚══════════════════════════╝\n\n" + "\n\n".join(lines),
        parse_mode="html",
        buttons=btns,
    )


# ---------------- ADMIN-ONLY USER DATA CONTROL PANEL ----------------

def find_account_by_id_or_index(acc_idx: int):
    if 0 <= acc_idx < len(added_accounts):
        return added_accounts[acc_idx]
    return None


async def show_admin_user_data_panel(event):
    if not added_accounts:
        await event.reply(
            "🗂️ <b>𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮 (0 𝗡𝘂𝗺𝗯𝗲𝗿𝘀)</b>\n𝗔𝗯𝗵𝗶 𝗸𝗶𝘀𝗶 𝗯𝗵𝗶 𝘂𝘀𝗲𝗿 𝗻𝗲 𝗸𝗼𝗶 𝗻𝘂𝗺𝗯𝗲𝗿 𝗮𝗱𝗱 𝗻𝗮𝗵𝗶 𝗸𝗶𝘆𝗮 𝗵𝗮𝗶.",
            parse_mode="html",
            buttons=bottom_ui_keyboard(ADMIN_CHAT_ID),
        )
        return

    btns = []
    lines = []
    for idx, rec in enumerate(added_accounts):
        p = rec.get("phone", "")
        lbl = rec.get("label") or p
        owner_id = rec.get("owner_id", ADMIN_CHAT_ID)
        owner_name = rec.get("owner_name") or str(owner_id)
        st = "🟢" if p in active_clients else "⚪"
        lines.append(f"{idx+1}. {st} <code>{lbl}</code> (<code>{p}</code>) — Owner: <b>{owner_name}</b> [<code>{owner_id}</code>]")
        btns.append([Button.inline(f"{st} {lbl} ({p})", f"udata_acc:{idx}".encode())])

    await event.reply(
        f"╔══════════════════════════╗\n"
        f"   🗂️ <b>𝗔𝗗𝗠𝗜𝗡 — 𝗨𝗦𝗘𝗥 𝗗𝗔𝗧𝗔 ({len(added_accounts)})</b> 🗂️\n"
        f"╚══════════════════════════╝\n"
        f"𝗞𝗶𝘀𝗶 𝗯𝗵𝗶 𝗻𝘂𝗺𝗯𝗲𝗿 𝗽𝗮𝗿 𝗰𝗹𝗶𝗰𝗸 𝗸𝗮𝗿𝗸𝗲 𝘂𝘀𝗸𝗮 𝗴𝗿𝗼𝘂𝗽, 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗮𝘂𝗿 𝗹𝗶𝗺𝗶𝘁 𝗰𝗼𝗻𝘁𝗿𝗼𝗹 𝗸𝗮𝗿𝗲𝗶𝗻:\n\n"
        + "\n".join(lines),
        parse_mode="html",
        buttons=btns,
    )


async def show_admin_account_control(event, acc_idx: int):
    rec = find_account_by_id_or_index(acc_idx)
    if not rec:
        await event.reply("⚠️ Account nahi mila.", parse_mode="html")
        return

    phone = rec.get("phone", "")
    lbl = rec.get("label") or phone
    owner_id = int(rec.get("owner_id", ADMIN_CHAT_ID))
    owner_name = rec.get("owner_name") or str(owner_id)
    prof = get_user_profile(owner_id)
    refresh_daily_counter(owner_id)

    st = "🟢 𝗔𝗰𝘁𝗶𝘃𝗲" if phone in active_clients else "⚪ 𝗢𝗳𝗳𝗹𝗶𝗻𝗲"
    dm_lim = int(prof.get("daily_limit", 20))
    grp_lim = int(prof.get("group_reply_daily_limit", 20))
    dm_today = int(prof.get("today_dm_sent", 0))
    grp_today = int(prof.get("today_group_sent", 0))
    grps = ", ".join([f"<code>{g}</code>" for g in prof.get("groups", [])]) or "None"

    btns = [
        [
            Button.inline("➕ 𝗔𝗱𝗱 𝗚𝗿𝗼𝘂𝗽 (𝗜𝘀 𝗡𝘂𝗺𝗯𝗲𝗿)", f"udata_addgrp:{acc_idx}".encode()),
            Button.inline("✉️ 𝗦𝗲𝗻𝗱 𝗚𝗿𝗼𝘂𝗽 𝗠𝘀𝗴", f"udata_sendmsg:{acc_idx}".encode()),
        ],
        [
            Button.inline("🎯 𝗦𝗲𝘁 𝗗𝗠 𝗟𝗶𝗺𝗶𝘁", f"udata_dmlim:{acc_idx}".encode()),
            Button.inline("📌 𝗦𝗲𝘁 𝗥𝗲𝗽𝗹𝘆 𝗟𝗶𝗺𝗶𝘁", f"udata_replim:{acc_idx}".encode()),
        ],
        [
            Button.inline("✏️ 𝗖𝗵𝗮𝗻𝗴𝗲 𝗗𝗠 𝗠𝘀𝗴", f"udata_dmtxt:{acc_idx}".encode()),
            Button.inline("📢 𝗖𝗵𝗮𝗻𝗴𝗲 𝗥𝗲𝗽𝗹𝘆 𝗠𝘀𝗴", f"udata_reptxt:{acc_idx}".encode()),
        ],
        [Button.inline("🔙 𝗕𝗮𝗰𝗸 𝘁𝗼 𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮", b"udata_back")],
    ]

    await event.reply(
        f"╔══════════════════════════╗\n"
        f"   🎛️ <b>𝗡𝗨𝗠𝗕𝗘𝗥 𝗖𝗢𝗡𝗧𝗥𝗢𝗟 𝗣𝗔𝗡𝗘𝗟</b> 🎛️\n"
        f"╚══════════════════════════╝\n"
        f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{phone}</code> ({st})\n"
        f"• <b>𝗔𝗰𝗰𝗼𝘂𝗻𝘁 𝗡𝗮𝗺𝗲:</b> <code>{lbl}</code>\n"
        f"• <b>𝗨𝘀𝗲𝗿 / 𝗢𝘄𝗻𝗲𝗿:</b> <b>{owner_name}</b> (<code>{owner_id}</code>)\n"
        f"• <b>𝗗𝗠 𝗟𝗶𝗺𝗶𝘁:</b> <b>{dm_today}</b> / <b>{dm_lim}</b>\n"
        f"• <b>𝗥𝗲𝗽𝗹𝘆 𝗟𝗶𝗺𝗶𝘁:</b> <b>{grp_today}</b> / <b>{grp_lim}</b>\n"
        f"• <b>𝗚𝗿𝗼𝘂𝗽𝘀 ({len(prof.get('groups', []))}):</b> {grps}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>𝗡𝗶𝗰𝗵𝗲 𝘀𝗲 𝗶𝘀 𝗻𝘂𝗺𝗯𝗲𝗿 𝗸𝗲 𝗹𝗶𝘆𝗲 𝗰𝗼𝗻𝘁𝗿𝗼𝗹 𝗰𝗵𝘂𝗻𝗲𝗶𝗻:</i>",
        parse_mode="html",
        buttons=btns,
    )


@log_bot.on(events.CallbackQuery())
async def on_callback_handler(event):
    global bot_message_tasks, scheduled_time_tasks
    data = (event.data or b"").decode("utf-8", errors="ignore")
    chat_id = event.chat_id

    # ---------------- BOT MESSAGE CALLBACKS ----------------
    if data == "botmsg_back":
        await event.answer()
        await show_bot_message_panel(event, chat_id)
        return

    if data == "botmsg_status":
        await event.answer()
        await show_bot_message_status_panel(event, chat_id)
        return

    if data == "botmsg_new_phone":
        wizard_states[chat_id] = {"mode": "awaiting_botmsg_phone"}
        await event.answer()
        await event.respond(
            "🤖 <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 — 𝗦𝘁𝗲𝗽 𝟭/𝟰: 𝗡𝘂𝗺𝗯𝗲𝗿 𝗟𝗼𝗴𝗶𝗻</b>\n"
            "𝗔𝗽𝗻𝗮 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>+919876543210</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if data.startswith("botmsg_pick:"):
        idx_s = data.split(":", 1)[1]
        accs = get_owner_bot_msg_accounts(chat_id)
        if not idx_s.isdigit() or int(idx_s) >= len(accs):
            await event.answer("Account not found!", alert=True)
            return
        acc = accs[int(idx_s)]
        wizard_states[chat_id] = {
            "mode": "awaiting_botmsg_bot",
            "phone": acc["phone"],
            "session": acc["session"],
            "account_label": acc["label"],
        }
        await event.answer()
        await event.respond(
            f"✅ <b>𝗦𝗲𝗹𝗲𝗰𝘁𝗲𝗱 𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{acc['label']}</code>\n\n"
            f"🤖 <b>𝗦𝘁𝗲𝗽 𝟮/𝟰: 𝗕𝗼𝘁 𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻</b>\n"
            f"𝗝𝗶𝘀 𝗯𝗼𝘁 𝗸𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘂𝘀𝗸𝗮 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>@Likeandcc8_bot</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if data.startswith("botmsg_tog:"):
        tid = data.split(":", 1)[1]
        for t in bot_message_tasks:
            if t.get("task_id") == tid and int(t.get("owner_id", ADMIN_CHAT_ID)) == int(chat_id):
                if t.get("status") == "active":
                    t["status"] = "paused"
                    await event.answer("Paused!")
                elif t.get("status") == "paused":
                    t["status"] = "active"
                    if int(t.get("repeat_sec", 0)) > 0:
                        nd = datetime.now() + timedelta(seconds=int(t["repeat_sec"]))
                        t["next_run_ts"] = nd.timestamp()
                        t["next_run_at"] = nd.strftime("%Y-%m-%d %H:%M:%S")
                    await event.answer("Resumed!")
                save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)
                break
        await show_bot_message_status_panel(event, chat_id)
        return

    if data.startswith("botmsg_del:"):
        tid = data.split(":", 1)[1]
        bot_message_tasks = [
            t for t in bot_message_tasks
            if not (t.get("task_id") == tid and int(t.get("owner_id", ADMIN_CHAT_ID)) == int(chat_id))
        ]
        save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)
        await event.answer("Deleted!")
        await show_bot_message_status_panel(event, chat_id)
        return

    # Outreach & Personal Auto DM callbacks (available to every user for their own isolated setup)
    if data == "outreach_rep_set":
        wizard_states[chat_id] = {"mode": "awaiting_outreach_dm_reply"}
        await event.answer()
        await event.respond(
            "✏️ <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗜𝗗 𝗗𝗠 𝗥𝗲𝗽𝗹𝘆 𝗠𝗲𝘀𝘀𝗮𝗴𝗲</b>\n"
            "𝗚𝗿𝗼𝘂𝗽 𝘄𝗮𝗹𝗲 𝗜𝗗 𝗽𝗮𝗿 𝗷𝗮𝗯 𝗸𝗼𝗶 𝗗𝗠 𝗸𝗮𝗿𝗲 𝘁𝗼𝗵 𝗷𝗼 𝗿𝗲𝗽𝗹𝘆 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘄𝗼 𝗹𝗶𝗸𝗵 𝗸𝗮𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if data == "outreach_rep_toggle":
        prof = get_user_profile(chat_id)
        curr = not bool(prof.get("outreach_dm_reply_enabled", True))
        prof["outreach_dm_reply_enabled"] = curr
        save_all_users_data()
        await event.answer(f"Outreach DM Reply {'ON' if curr else 'OFF'}")
        await show_outreach_dm_reply_panel(event, chat_id)
        return

    if data == "personal_dm_login":
        wizard_states[chat_id] = {"mode": "awaiting_personal_phone"}
        await event.answer()
        await event.respond(
            "📲 <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗟𝗼𝗴𝗶𝗻</b>\n"
            "𝗔𝗽𝗻𝗮 𝗽𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>+919876543210</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if data == "personal_dm_set":
        wizard_states[chat_id] = {"mode": "awaiting_personal_dm_msg"}
        await event.answer()
        await event.respond(
            "✏️ <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗠𝗲𝘀𝘀𝗮𝗴𝗲</b>\n"
            "𝗝𝗮𝗯 𝗸𝗼𝗶 𝗮𝗮𝗽𝗸𝗶 𝗽𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗜𝗗 𝗽𝗮𝗿 𝗗𝗠 𝗸𝗮𝗿𝗲 𝘁𝗼𝗵 𝗷𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘄𝗼 𝗹𝗶𝗸𝗵 𝗸𝗮𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if data == "personal_dm_toggle":
        prof = get_user_profile(chat_id)
        curr = not bool(prof.get("personal_auto_dm_enabled", True))
        prof["personal_auto_dm_enabled"] = curr
        save_all_users_data()
        await event.answer(f"Personal Auto DM {'ON' if curr else 'OFF'}")
        await show_personal_auto_dm_panel(event, chat_id)
        return

    # Time Data callbacks (available to all users)
    if data == "timedata_start":
        wizard_states[chat_id] = {"mode": "awaiting_timedata_phone"}
        await event.answer()
        await event.respond(
            "⏰ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 — 𝗦𝘁𝗲𝗽 𝟭/𝟰: 𝗡𝘂𝗺𝗯𝗲𝗿 𝗔𝗱𝗱 𝗞𝗮𝗿𝗲𝗶𝗻</b>\n"
            "𝗝𝗶𝘀 𝗻𝘂𝗺𝗯𝗲𝗿 𝘀𝗲 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘄𝗼 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>+919876543210</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if data == "timedata_clear":
        scheduled_time_tasks = [
            t for t in scheduled_time_tasks
            if not (int(t.get("owner_id", ADMIN_CHAT_ID)) == int(chat_id) and t.get("status") == "pending")
        ]
        save_json(TIME_TASKS_FILE, scheduled_time_tasks)
        await event.answer("Pending timers cleared!")
        await show_time_data_panel(event, chat_id)
        return

    # Admin-only User Data callbacks
    if data.startswith("udata_"):
        if not is_admin_user(chat_id):
            await event.answer("Admin Only!", alert=True)
            return
        await event.answer()

        if data == "udata_back":
            await show_admin_user_data_panel(event)
            return

        parts = data.split(":", 1)
        action = parts[0]
        acc_idx = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else -1
        rec = find_account_by_id_or_index(acc_idx)
        if not rec:
            await event.respond("⚠️ Account nahi mila.", parse_mode="html")
            return

        phone = rec.get("phone", "")
        lbl = rec.get("label") or phone
        owner_id = int(rec.get("owner_id", ADMIN_CHAT_ID))

        if action == "udata_acc":
            await show_admin_account_control(event, acc_idx)
        elif action == "udata_addgrp":
            wizard_states[chat_id] = {"mode": "admin_udata_add_group", "acc_idx": acc_idx}
            await event.respond(
                f"➕ <b>𝗔𝗱𝗱 𝗚𝗿𝗼𝘂𝗽 𝗳𝗼𝗿 <code>{lbl}</code> (<code>{phone}</code>)</b>\n"
                f"𝗡𝗮𝘆𝗮 𝗴𝗿𝗼𝘂𝗽 <code>@username</code>, link 𝘆𝗮 group ID 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        elif action == "udata_sendmsg":
            wizard_states[chat_id] = {"mode": "admin_udata_send_target", "acc_idx": acc_idx}
            await event.respond(
                f"✉️ <b>𝗦𝗲𝗻𝗱 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗳𝗿𝗼𝗺 <code>{lbl}</code> (<code>{phone}</code>)</b>\n"
                f"𝗞𝗶𝘀 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶? 𝗚𝗿𝗼𝘂𝗽 <code>@username</code> 𝘆𝗮 group ID 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        elif action == "udata_dmlim":
            wizard_states[chat_id] = {"mode": "admin_udata_dm_limit", "acc_idx": acc_idx}
            await event.respond(
                f"🎯 <b>𝗦𝗲𝘁 𝗗𝗠 𝗟𝗶𝗺𝗶𝘁 𝗳𝗼𝗿 <code>{lbl}</code></b>\n"
                f"𝗡𝗮𝘆𝗮 𝗗𝗠 𝗱𝗮𝗶𝗹𝘆 𝗹𝗶𝗺𝗶𝘁 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>30</code>):",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        elif action == "udata_replim":
            wizard_states[chat_id] = {"mode": "admin_udata_reply_limit", "acc_idx": acc_idx}
            await event.respond(
                f"📌 <b>𝗦𝗲𝘁 𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗟𝗶𝗺𝗶𝘁 𝗳𝗼𝗿 <code>{lbl}</code></b>\n"
                f"𝗡𝗮𝘆𝗮 𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗹𝗶𝗺𝗶𝘁 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>30</code>):",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        elif action == "udata_dmtxt":
            wizard_states[chat_id] = {"mode": "admin_udata_dm_msg", "acc_idx": acc_idx}
            await event.respond(
                f"✏️ <b>𝗖𝗵𝗮𝗻𝗴𝗲 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠 𝗠𝘀𝗴 𝗳𝗼𝗿 <code>{lbl}</code></b>\n"
                f"𝗡𝗮𝘆𝗮 𝗗𝗠 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        elif action == "udata_reptxt":
            wizard_states[chat_id] = {"mode": "admin_udata_reply_msg", "acc_idx": acc_idx}
            await event.respond(
                f"📢 <b>𝗖𝗵𝗮𝗻𝗴𝗲 𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗠𝘀𝗴 𝗳𝗼𝗿 <code>{lbl}</code></b>\n"
                f"𝗡𝗮𝘆𝗮 𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )


async def show_accounts_list(event, uid: int):
    user_accs = get_owner_outreach_accounts(uid)
    user_active = get_owner_active_clients(uid)
    prof = get_user_profile(uid)
    lines = []
    if user_accs:
        lines.append("📡 <b>𝗔𝗮𝗽𝗸𝗲 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗔𝗰𝗰𝗼𝘂𝗻𝘁𝘀 (𝗚𝗿𝗼𝘂𝗽 + 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠):</b>")
        for idx, rec in enumerate(user_accs, start=1):
            p = rec.get("phone")
            lbl = rec.get("label") or p
            active_mark = "🟢 𝗔𝗰𝘁𝗶𝘃𝗲" if p in user_active else "⚪ 𝗢𝗳𝗳𝗹𝗶𝗻𝗲"
            lines.append(f"  {idx}. <code>{lbl}</code> — {active_mark}")
    else:
        lines.append("📡 <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗔𝗰𝗰𝗼𝘂𝗻𝘁𝘀:</b> 𝗡𝗼𝗻𝗲 (➕ 𝗔𝗱𝗱 𝗡𝘂𝗺𝗯𝗲𝗿 𝘀𝗲 𝗮𝗱𝗱 𝗸𝗮𝗿𝗲𝗶𝗻)")

    lines.append("")
    auto_dm_rec = prof.get("auto_dm_account") or {}
    p_info = personal_dm_clients.get(uid)
    if p_info:
        lines.append(f"🤖 <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗜𝗗:</b>\n  • <code>{p_info['label']}</code> — 🟢 𝗔𝗰𝘁𝗶𝘃𝗲 (𝗗𝗠 𝗢𝗻𝗹𝘆)")
    elif auto_dm_rec.get("phone"):
        lines.append(f"🤖 <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗜𝗗:</b>\n  • <code>{auto_dm_rec.get('label') or auto_dm_rec.get('phone')}</code> — ⚪ 𝗢𝗳𝗳𝗹𝗶𝗻𝗲")
    else:
        lines.append("🤖 <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗜𝗗:</b> 𝗡𝗼𝘁 𝗦𝗲𝘁 (🤖 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝘀𝗲 𝗹𝗼𝗴𝗶𝗻 𝗸𝗮𝗿𝗲𝗶𝗻)")

    await event.reply(
        f"╔══════════════════════════╗\n"
        f"     📱 <b>𝗖𝗢𝗡𝗡𝗘𝗖𝗧𝗘𝗗 𝗜𝗗𝘀</b> 📱\n"
        f"╚══════════════════════════╝\n" + "\n".join(lines),
        parse_mode="html",
        buttons=bottom_ui_keyboard(uid),
    )


async def show_saved_ids(event, uid: int):
    user_ids = get_owner_saved_ids(uid)
    if not user_ids:
        await event.reply(
            "🆔 <b>𝗦𝗮𝘃𝗲𝗱 𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲 𝗜𝗗𝘀 (0)</b>\n𝗔𝗯𝗵𝗶 𝗮𝗮𝗽𝗸𝗲 𝗴𝗿𝗼𝘂𝗽𝘀 𝘀𝗲 𝗸𝗶𝘀𝗶 𝘂𝘀𝗲𝗿𝗻𝗮𝗺𝗲 𝘄𝗮𝗹𝗲 𝘂𝘀𝗲𝗿 𝗸𝗶 𝗜𝗗 𝘀𝗮𝘃𝗲 𝗻𝗮𝗵𝗶 𝗵𝘂𝗶 𝗵𝗮𝗶.",
            parse_mode="html",
            buttons=bottom_ui_keyboard(uid),
        )
        return
    recent = user_ids[-25:]
    lines = [f"  • <code>{x.get('username')}</code> — <code>{x.get('id')}</code>" for x in recent]
    await event.reply(
        f"🆔 <b>𝗦𝗮𝘃𝗲𝗱 𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲 𝗜𝗗𝘀 (𝗧𝗼𝘁𝗮𝗹: {len(user_ids)})</b>\n" + "\n".join(lines),
        parse_mode="html",
        buttons=bottom_ui_keyboard(uid),
    )


@log_bot.on(events.NewMessage())
async def on_message_handler(event):
    if event.out or not event.is_private:
        return

    # Deduplication & 1.5s button tap debounce
    msg_uid = (event.chat_id, event.id)
    if msg_uid in processed_bot_msg_ids:
        return
    processed_bot_msg_ids.add(msg_uid)
    if len(processed_bot_msg_ids) > 4000:
        processed_bot_msg_ids.clear()

    _raw_txt = (event.raw_text or "").strip()
    _now_ts = datetime.now().timestamp()
    _last_hit = last_user_action_ts.get((event.chat_id, _raw_txt), 0.0)
    if _raw_txt and (_now_ts - _last_hit) < 1.5:
        return
    if _raw_txt:
        last_user_action_ts[(event.chat_id, _raw_txt)] = _now_ts

    text = _raw_txt
    chat_id = event.chat_id
    sender = await event.get_sender()
    sender_name = (
        f"{getattr(sender, 'first_name', '') or ''} (@{sender.username})"
        if getattr(sender, "username", None)
        else (getattr(sender, "first_name", None) or str(chat_id))
    ).strip()

    prof = get_user_profile(chat_id)
    dm_lim = int(prof.get("daily_limit", 20))
    grp_lim = int(prof.get("group_reply_daily_limit", 20))

    if text == "/start":
        wizard_states.pop(chat_id, None)
        await event.reply(
            build_vip_dashboard_text(chat_id),
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if text in ("🗂️ 𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮", "🗂️ User Data"):
        if not is_admin_user(chat_id):
            await event.reply("⛔ 𝗬𝗲 𝗯𝘂𝘁𝘁𝗼𝗻 𝘀𝗶𝗿𝗳 𝗔𝗱𝗺𝗶𝗻 𝗸𝗲 𝗹𝗶𝘆𝗲 𝗵𝗮𝗶.", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        wizard_states.pop(chat_id, None)
        await show_admin_user_data_panel(event)
        return

    if text in ("⏰ 𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮", "⏰ Time Data"):
        wizard_states.pop(chat_id, None)
        await show_time_data_panel(event, chat_id)
        return

    if text in ("🤖 𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲", "🤖 Bot Message"):
        wizard_states.pop(chat_id, None)
        await show_bot_message_panel(event, chat_id)
        return

    if text in ("➕ 𝗔𝗱𝗱 𝗡𝘂𝗺𝗯𝗲𝗿", "➕ Add Number"):
        wizard_states[chat_id] = {"mode": "awaiting_add_phone", "owner_name": sender_name}
        await event.reply(
            "➕ <b>𝗔𝗱𝗱 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗡𝘂𝗺𝗯𝗲𝗿</b>\n𝗚𝗿𝗼𝘂𝗽 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗲 𝘄𝗮𝗹𝗮 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>+919876543210</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if text in ("👥 𝗔𝗱𝗱 𝗚𝗿𝗼𝘂𝗽", "👥 Add Group"):
        wizard_states[chat_id] = {"mode": "awaiting_add_group"}
        grp_list = ", ".join([f"<code>{g}</code>" for g in prof.get("groups", [])]) or "None"
        await event.reply(
            f"👥 <b>𝗔𝗱𝗱 𝗪𝗮𝘁𝗰𝗵 𝗚𝗿𝗼𝘂𝗽</b>\n𝗖𝘂𝗿𝗿𝗲𝗻𝘁: {grp_list}\n\n𝗡𝗮𝘆𝗮 𝗴𝗿𝗼𝘂𝗽 <code>@username</code> 𝘆𝗮 𝗹𝗶𝗻𝗸 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if text in ("✉️ 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠", "✉️ DM Msg"):
        wizard_states[chat_id] = {"mode": "awaiting_custom_dm_text"}
        await event.reply(
            f"✉️ <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 (𝗚𝗿𝗼𝘂𝗽 𝗨𝘀𝗲𝗿𝘀 𝗸𝗼 𝗷𝗮𝘆𝗲𝗴𝗮)</b>\n𝗖𝘂𝗿𝗿𝗲𝗻𝘁:\n<code>{get_dm_message_text(chat_id)[:350]}</code>\n\n𝗡𝗮𝘆𝗮 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if text in ("💬 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗥𝗲𝗽𝗹𝘆",):
        wizard_states.pop(chat_id, None)
        await show_outreach_dm_reply_panel(event, chat_id)
        return

    if text in ("🤖 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠", "🤖 Auto DM"):
        wizard_states.pop(chat_id, None)
        await show_personal_auto_dm_panel(event, chat_id)
        return

    if text in ("📢 𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗠𝘀𝗴", "💬 Group Reply Msg"):
        wizard_states[chat_id] = {"mode": "awaiting_group_reply_text"}
        del_sec = get_delete_timer_seconds(chat_id)
        await event.reply(
            f"📢 <b>𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗠𝗲𝘀𝘀𝗮𝗴𝗲</b> (𝗗𝗲𝗹𝗲𝘁𝗲 𝗧𝗶𝗺𝗲𝗿: <b>{del_sec}s</b>)\n"
            f"𝗖𝘂𝗿𝗿𝗲𝗻𝘁:\n<code>{get_group_reply_text(chat_id)[:350]}</code>\n\n"
            f"𝗡𝗮𝘆𝗮 𝗴𝗿𝗼𝘂𝗽 𝗿𝗲𝗽𝗹𝘆 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if text in ("🗑️ 𝗗𝗲𝗹𝗲𝘁𝗲 𝗧𝗶𝗺𝗲𝗿", "🗑️ Delete Timer"):
        wizard_states[chat_id] = {"mode": "awaiting_delete_timer"}
        curr_del = get_delete_timer_seconds(chat_id)
        await event.reply(
            f"🗑️ <b>𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗗𝗲𝗹𝗲𝘁𝗲 𝗧𝗶𝗺𝗲𝗿</b>\n"
            f"𝗖𝘂𝗿𝗿𝗲𝗻𝘁: <b>{curr_del} seconds</b> {'(Auto-Delete OFF)' if curr_del == 0 else ''}\n\n"
            f"𝗞𝗶𝘁𝗻𝗲 𝘀𝗲𝗰𝗼𝗻𝗱𝘀 𝗯𝗮𝗮𝗱 𝗴𝗿𝗼𝘂𝗽 𝗿𝗲𝗽𝗹𝘆 𝗱𝗲𝗹𝗲𝘁𝗲 𝗵𝗼 𝘄𝗼 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>10</code>, <code>30</code>, 𝘆𝗮 <code>0</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if text in ("⏱️ 𝗦𝗲𝗻𝗱 𝗧𝗶𝗺𝗲𝗿", "⏱️ Timer"):
        wizard_states[chat_id] = {"mode": "awaiting_timer_values"}
        await event.reply(
            f"⏱️ <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗦𝗲𝗻𝗱 𝗧𝗶𝗺𝗲𝗿</b> (𝗖𝘂𝗿𝗿𝗲𝗻𝘁: <b>{prof['min_delay']}s – {prof['max_delay']}s</b>)\n𝗠𝗶𝗻 𝗮𝘂𝗿 𝗺𝗮𝘅 𝘀𝗲𝗰𝗼𝗻𝗱𝘀 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>75 150</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if text in ("🎯 𝗗𝗠 𝗟𝗶𝗺𝗶𝘁", "🎯 DM Limit"):
        wizard_states[chat_id] = {"mode": "awaiting_daily_limit"}
        await event.reply(f"🎯 <b>𝗗𝗠 𝗗𝗮𝗶𝗹𝘆 𝗟𝗶𝗺𝗶𝘁</b> (𝗖𝘂𝗿𝗿𝗲𝗻𝘁: <b>{dm_lim}</b>/day)\n𝗡𝗮𝘆𝗮 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    if text in ("📌 𝗥𝗲𝗽𝗹𝘆 𝗟𝗶𝗺𝗶𝘁", "📌 Reply Limit"):
        wizard_states[chat_id] = {"mode": "awaiting_group_reply_limit"}
        await event.reply(f"📌 <b>𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗗𝗮𝗶𝗹𝘆 𝗟𝗶𝗺𝗶𝘁</b> (𝗖𝘂𝗿𝗿𝗲𝗻𝘁: <b>{grp_lim}</b>/day)\n𝗡𝗮𝘆𝗮 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    if text in ("📣 𝗔𝗱𝗺𝗶𝗻 𝗠𝘀𝗴", "📣 Admin Msg"):
        wizard_states[chat_id] = {"mode": "awaiting_admin_broadcast"}
        await event.reply("📣 𝗝𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗮𝗮𝗽𝗸𝗲 𝘀𝗮𝗯 𝘄𝗮𝘁𝗰𝗵𝗲𝗱 𝗴𝗿𝗼𝘂𝗽𝘀 𝗺𝗲𝗶𝗻 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘄𝗼 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    if text in ("📱 𝗔𝗰𝗰𝗼𝘂𝗻𝘁𝘀", "📱 Accounts"):
        await show_accounts_list(event, chat_id)
        return

    if text in ("🆔 𝗦𝗮𝘃𝗲𝗱 𝗜𝗗𝘀", "🆔 IDs"):
        await show_saved_ids(event, chat_id)
        return

    if text in ("📊 𝗩𝗜𝗣 𝗦𝘁𝗮𝘁𝘂𝘀", "📊 Status", "/status"):
        await send_status_msg(event, chat_id)
        return

    if text.startswith("/addgroup"):
        parts = text.split(maxsplit=1)
        if len(parts) >= 2:
            grp = parse_chat_target(parts[1])
            if grp not in prof["groups"]:
                prof["groups"].append(grp)
                save_all_users_data()
            await event.reply(f"✅ 𝗚𝗿𝗼𝘂𝗽 𝗮𝗱𝗱𝗲𝗱: <code>{grp}</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    if text == "/pause":
        prof["paused"] = True
        save_all_users_data()
        await event.reply("⏸️ 𝗣𝗮𝘂𝘀𝗲𝗱.", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    if text == "/resume":
        prof["paused"] = False
        save_all_users_data()
        await event.reply("▶️ 𝗥𝗲𝘀𝘂𝗺𝗲𝗱.", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    wiz = wizard_states.get(chat_id)
    if not wiz:
        return

    mode = wiz.get("mode")

    # ---------------- BOT MESSAGE WIZARD (Number -> Login -> Bot -> Message -> Time) ----------------
    if mode == "awaiting_botmsg_phone":
        phone_clean = normalize_phone_input(text)
        existing_acc = next(
            (a for a in get_owner_bot_msg_accounts(chat_id) if a.get("phone") == phone_clean and a.get("session")),
            None,
        )
        if existing_acc:
            wizard_states[chat_id] = {
                "mode": "awaiting_botmsg_bot",
                "phone": phone_clean,
                "session": existing_acc["session"],
                "account_label": existing_acc.get("label") or phone_clean,
            }
            await event.reply(
                f"✅ <b>𝗟𝗼𝗴𝗴𝗲𝗱 𝗜𝗻:</b> <code>{existing_acc.get('label') or phone_clean}</code>\n\n"
                f"🤖 <b>𝗦𝘁𝗲𝗽 𝟮/𝟰: 𝗕𝗼𝘁 𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻</b>\n"
                f"𝗝𝗶𝘀 𝗯𝗼𝘁 𝗸𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘂𝘀𝗸𝗮 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>@Likeandcc8_bot</code>):",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

        try:
            clean_p = await start_number_otp(chat_id, text, purpose="bot_msg")
            wizard_states[chat_id] = {"mode": "awaiting_add_code", "owner_name": sender_name}
            await event.reply(
                f"📲 <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗟𝗼𝗴𝗶𝗻:</b> <code>{clean_p}</code> 𝗽𝗮𝗿 𝗢𝗧𝗣 𝗯𝗵𝗲𝗷 𝗱𝗶𝘆𝗮 𝗴𝗮𝘆𝗮 𝗵𝗮𝗶.\n𝗧𝗲𝗹𝗲𝗴𝗿𝗮𝗺 𝗺𝗲𝗶𝗻 𝗮𝗮𝘆𝗮 𝗵𝘂𝗮 𝗢𝗧𝗣 𝗰𝗼𝗱𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        except Exception as e:
            wizard_states.pop(chat_id, None)
            await event.reply(f"❌ OTP error: <code>{e}</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    if mode == "awaiting_botmsg_bot":
        bot_target = parse_chat_target(text)
        if not bot_target:
            await event.reply("⚠️ 𝗦𝗮𝗵𝗶 𝗕𝗼𝘁 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        wiz["bot_username"] = str(bot_target)
        wiz["mode"] = "awaiting_botmsg_text"
        await event.reply(
            f"✅ <b>𝗕𝗼𝘁 𝗦𝗲𝘁:</b> <code>{bot_target}</code>\n\n"
            f"💬 <b>𝗦𝘁𝗲𝗽 𝟯/𝟰: 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻</b>\n"
            f"𝗝𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 / 𝗰𝗼𝗺𝗺𝗮𝗻𝗱 𝗯𝗼𝘁 𝗸𝗼 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘄𝗼 𝗹𝗶𝗸𝗵 𝗸𝗮𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>/start</code>):",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if mode == "awaiting_botmsg_text":
        wiz["message"] = text
        wiz["mode"] = "awaiting_botmsg_time"
        await event.reply(
            f"✅ <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗦𝗲𝘁:</b> <code>{text[:150]}</code>\n\n"
            f"⏰ <b>𝗦𝘁𝗲𝗽 𝟰/𝟰: 𝗧𝗶𝗺𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻</b>\n"
            f"• <b>𝗥𝗲𝗽𝗲𝗮𝘁 𝗜𝗻𝘁𝗲𝗿𝘃𝗮𝗹:</b> <code>10m</code>, <code>30s</code>, <code>1h</code> (bar-bar bhejega)\n"
            f"• <b>𝗙𝗶𝘅𝗲𝗱 𝗧𝗶𝗺𝗲 (1-Time):</b> <code>14:30</code>, <code>09:45 PM</code>, <code>2026-12-30 18:00</code>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if mode == "awaiting_botmsg_time":
        run_dt, repeat_sec, mode_label = parse_bot_msg_time_spec(text)
        if not run_dt:
            await event.reply(
                "⚠️ 𝗧𝗶𝗺𝗲 𝗳𝗼𝗿𝗺𝗮𝘁 𝘀𝗮𝗺𝗮𝗷𝗵 𝗻𝗮𝗵𝗶 𝗮𝗮𝘆𝗮!\n"
                "𝗔𝗶𝘀𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻: <code>10m</code>, <code>1h</code>, <code>30s</code>, <code>15:30</code> 𝘆𝗮 <code>08:15 PM</code>:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return
        task_rec = {
            "task_id": uuid.uuid4().hex[:8],
            "owner_id": int(chat_id),
            "phone": wiz["phone"],
            "session": wiz["session"],
            "account_label": wiz["account_label"],
            "bot_username": wiz["bot_username"],
            "message": wiz["message"],
            "repeat_sec": repeat_sec,
            "mode_label": mode_label,
            "next_run_ts": run_dt.timestamp(),
            "next_run_at": run_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "sent_count": 0,
            "last_sent_at": "",
            "last_error": "",
            "status": "active",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        bot_message_tasks.append(task_rec)
        save_json(BOT_MSG_TASKS_FILE, bot_message_tasks)
        wizard_states.pop(chat_id, None)
        await event.reply(
            f"╔══════════════════════════╗\n"
            f"   🎉 <b>𝗕𝗢𝗧 𝗠𝗘𝗦𝗦𝗔𝗚𝗘 𝗦𝗘𝗧!</b> 🎉\n"
            f"╚══════════════════════════╝\n"
            f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{task_rec['account_label']}</code>\n"
            f"• <b>𝗕𝗼𝘁:</b> <code>{task_rec['bot_username']}</code>\n"
            f"• <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲:</b> <code>{task_rec['message'][:200]}</code>\n"
            f"• <b>𝗧𝗶𝗺𝗲 / 𝗠𝗼𝗱𝗲:</b> <b>{mode_label}</b>\n"
            f"• <b>𝗡𝗲𝘅𝘁 𝗥𝘂𝗻:</b> <code>{task_rec['next_run_at']}</code>\n\n"
            f"<i>𝗜𝘀𝗶 𝗻𝘂𝗺𝗯𝗲𝗿 𝗽𝗮𝗿 𝗮𝘂𝗿 𝗯𝗼𝘁 𝗮𝗱𝗱 𝗸𝗮𝗿𝗻𝗲 𝗸𝗲 𝗹𝗶𝘆𝗲 🤖 𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗽𝗮𝗿 𝘁𝗮𝗽 𝗸𝗮𝗿𝗲𝗶𝗻!</i>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    # ---------------- TIME DATA WIZARD (Number -> Login -> Group ID -> Time -> Message) ----------------
    if mode == "awaiting_timedata_phone":
        phone_clean = normalize_phone_input(text)
        existing_acc = next(
            (r for r in added_accounts if r.get("phone") == phone_clean and int(r.get("owner_id", ADMIN_CHAT_ID)) == int(chat_id)),
            None,
        )
        if existing_acc and existing_acc.get("session"):
            wizard_states[chat_id] = {
                "mode": "awaiting_timedata_group",
                "phone": phone_clean,
                "session": existing_acc["session"],
                "account_label": existing_acc.get("label") or phone_clean,
            }
            await event.reply(
                f"✅ <b>𝗟𝗼𝗴𝗴𝗲𝗱 𝗜𝗻:</b> <code>{existing_acc.get('label') or phone_clean}</code>\n\n"
                f"📍 <b>𝗦𝘁𝗲𝗽 𝟮/𝟰:</b> 𝗚𝗿𝗼𝘂𝗽 𝗜𝗗 𝘆𝗮 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗶𝘀 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶):",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

        try:
            clean_p = await start_number_otp(chat_id, text, purpose="time_data")
            wizard_states[chat_id] = {"mode": "awaiting_add_code", "owner_name": sender_name}
            await event.reply(
                f"📲 <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝗟𝗼𝗴𝗶𝗻:</b> <code>{clean_p}</code> 𝗽𝗮𝗿 𝗢𝗧𝗣 𝗯𝗵𝗲𝗷 𝗱𝗶𝘆𝗮 𝗴𝗮𝘆𝗮 𝗵𝗮𝗶.\n𝗧𝗲𝗹𝗲𝗴𝗿𝗮𝗺 𝗺𝗲𝗶𝗻 𝗮𝗮𝘆𝗮 𝗵𝘂𝗮 𝗢𝗧𝗣 𝗰𝗼𝗱𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        except Exception as e:
            wizard_states.pop(chat_id, None)
            await event.reply(f"❌ OTP error: <code>{e}</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        return

    if mode == "awaiting_timedata_group":
        grp_target = parse_chat_target(text)
        if not grp_target:
            await event.reply("⚠️ 𝗦𝗮𝗵𝗶 𝗚𝗿𝗼𝘂𝗽 𝗜𝗗 𝘆𝗮 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        wiz["group"] = str(grp_target)
        wiz["mode"] = "awaiting_timedata_time"
        await event.reply(
            f"✅ <b>𝗚𝗿𝗼𝘂𝗽 𝗦𝗲𝘁:</b> <code>{grp_target}</code>\n\n"
            f"🕒 <b>𝗦𝘁𝗲𝗽 𝟯/𝟰: 𝗧𝗶𝗺𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻</b>\n"
            f"𝗞𝗶𝘀 𝘁𝗶𝗺𝗲 𝗽𝗮𝗿 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗷𝗮𝗻𝗮 𝗰𝗵𝗮𝗵𝗶𝘆𝗲?\n"
            f"• 𝗘𝘅𝗮𝗺𝗽𝗹𝗲𝘀: <code>14:30</code>, <code>09:45 PM</code>, <code>2026-12-01 18:00</code>, 𝘆𝗮 <code>10m</code> (10 min baad)",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if mode == "awaiting_timedata_time":
        dt_obj = parse_scheduled_datetime(text)
        if not dt_obj:
            await event.reply(
                "⚠️ 𝗧𝗶𝗺𝗲 𝗳𝗼𝗿𝗺𝗮𝘁 𝘀𝗮𝗺𝗮𝗷𝗵 𝗻𝗮𝗵𝗶 𝗮𝗮𝘆𝗮!\n"
                "𝗔𝗶𝘀𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻: <code>15:30</code> 𝘆𝗮 <code>08:15 PM</code> 𝘆𝗮 <code>2026-12-01 20:00</code> 𝘆𝗮 <code>5m</code>:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return
        wiz["run_ts"] = dt_obj.timestamp()
        wiz["run_at"] = dt_obj.strftime("%Y-%m-%d %H:%M:%S")
        wiz["mode"] = "awaiting_timedata_msg"
        await event.reply(
            f"✅ <b>𝗧𝗶𝗺𝗲 𝗦𝗲𝘁:</b> <code>{wiz['run_at']}</code>\n\n"
            f"💬 <b>𝗦𝘁𝗲𝗽 𝟰/𝟰: 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻</b>\n"
            f"𝗝𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗶𝘀 𝘁𝗶𝗺𝗲 𝗽𝗮𝗿 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘄𝗼 𝗹𝗶𝗸𝗵 𝗸𝗮𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    if mode == "awaiting_timedata_msg":
        task_rec = {
            "task_id": uuid.uuid4().hex[:8],
            "owner_id": int(chat_id),
            "phone": wiz["phone"],
            "session": wiz["session"],
            "account_label": wiz["account_label"],
            "group": wiz["group"],
            "run_ts": wiz["run_ts"],
            "run_at": wiz["run_at"],
            "message": text,
            "status": "pending",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        scheduled_time_tasks.append(task_rec)
        save_json(TIME_TASKS_FILE, scheduled_time_tasks)
        wizard_states.pop(chat_id, None)
        await event.reply(
            f"🎉 <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝗦𝗰𝗵𝗲𝗱𝘂𝗹𝗲 𝗦𝗮𝘃𝗲𝗱!</b>\n"
            f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{task_rec['account_label']}</code>\n"
            f"• <b>𝗚𝗿𝗼𝘂𝗽:</b> <code>{task_rec['group']}</code>\n"
            f"• <b>𝗦𝗰𝗵𝗲𝗱𝘂𝗹𝗲𝗱 𝗧𝗶𝗺𝗲:</b> <code>{task_rec['run_at']}</code>\n"
            f"• <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲:</b> <code>{text[:250]}</code>\n\n"
            f"⏰ <i>𝗧𝗵𝗶𝗸 𝗶𝘀𝗶 𝘁𝗶𝗺𝗲 𝗽𝗮𝗿 𝘆𝗲 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗮𝘂𝘁𝗼𝗺𝗮𝘁𝗶𝗰 𝗰𝗵𝗮𝗹𝗮 𝗷𝗮𝘆𝗲𝗴𝗮!</i>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )
        return

    # ---------------- ADMIN USER DATA CONTROL WIZARDS ----------------
    if mode.startswith("admin_udata_") and is_admin_user(chat_id):
        acc_idx = int(wiz.get("acc_idx", -1))
        rec = find_account_by_id_or_index(acc_idx)
        if not rec:
            wizard_states.pop(chat_id, None)
            await event.reply("⚠️ Account nahi mila.", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return

        target_phone = rec.get("phone", "")
        target_lbl = rec.get("label") or target_phone
        target_owner = int(rec.get("owner_id", ADMIN_CHAT_ID))
        target_prof = get_user_profile(target_owner)

        if mode == "admin_udata_add_group":
            grp = parse_chat_target(text)
            if grp and grp not in target_prof["groups"]:
                target_prof["groups"].append(grp)
                save_all_users_data()
            wizard_states.pop(chat_id, None)
            await event.reply(
                f"✅ <b>𝗚𝗿𝗼𝘂𝗽 𝗔𝗱𝗱𝗲𝗱 𝗳𝗼𝗿 <code>{target_lbl}</code>:</b> <code>{grp}</code>",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

        if mode == "admin_udata_send_target":
            grp = parse_chat_target(text)
            wiz["target_group"] = str(grp)
            wiz["mode"] = "admin_udata_send_text"
            await event.reply(
                f"✉️ <b>𝗚𝗿𝗼𝘂𝗽:</b> <code>{grp}</code>\n"
                f"𝗔𝗯 𝘄𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗹𝗶𝗸𝗵 𝗸𝗮𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 𝗷𝗼 <code>{target_lbl}</code> 𝘀𝗲 𝗶𝘀 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

        if mode == "admin_udata_send_text":
            target_grp = parse_chat_target(wiz.get("target_group", ""))
            wizard_states.pop(chat_id, None)
            client_entry = active_clients.get(target_phone)
            if not client_entry:
                await connect_stored_account(rec)
                client_entry = active_clients.get(target_phone)
            if not client_entry:
                await event.reply(f"❌ <code>{target_lbl}</code> offline hai.", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
                return
            try:
                await client_entry["client"].send_message(target_grp, text)
                await event.reply(
                    f"✅ <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗦𝗲𝗻𝘁!</b>\n"
                    f"• <b>𝗙𝗿𝗼𝗺 𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{target_lbl}</code> (<code>{target_phone}</code>)\n"
                    f"• <b>𝗧𝗼 𝗚𝗿𝗼𝘂𝗽:</b> <code>{target_grp}</code>\n"
                    f"• <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲:</b> <code>{text[:250]}</code>",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
            except Exception as e:
                await event.reply(f"❌ Send error: <code>{e}</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return

        if mode == "admin_udata_dm_limit":
            if not text.isdigit() or int(text) < 1:
                await event.reply("⚠️ Sahi number bhejein (jaise <code>25</code>):", parse_mode="html")
                return
            target_prof["daily_limit"] = int(text)
            save_all_users_data()
            wizard_states.pop(chat_id, None)
            await event.reply(
                f"✅ <b><code>{target_lbl}</code> ka DM Limit:</b> <b>{text}</b>/day set ho gaya!",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

        if mode == "admin_udata_reply_limit":
            if not text.isdigit() or int(text) < 1:
                await event.reply("⚠️ Sahi number bhejein (jaise <code>25</code>):", parse_mode="html")
                return
            target_prof["group_reply_daily_limit"] = int(text)
            save_all_users_data()
            wizard_states.pop(chat_id, None)
            await event.reply(
                f"✅ <b><code>{target_lbl}</code> ka Group Reply Limit:</b> <b>{text}</b>/day set ho gaya!",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

        if mode == "admin_udata_dm_msg":
            target_prof["custom_dm_message"] = text
            save_all_users_data()
            wizard_states.pop(chat_id, None)
            await event.reply(
                f"✅ <b><code>{target_lbl}</code> ka Outreach DM Msg updated!</b>",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

        if mode == "admin_udata_reply_msg":
            target_prof["group_reply_message"] = text
            save_all_users_data()
            wizard_states.pop(chat_id, None)
            await event.reply(
                f"✅ <b><code>{target_lbl}</code> ka Group Reply Msg updated!</b>",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
            return

    # ---------------- STANDARD & OTP WIZARDS ----------------
    if mode == "awaiting_add_phone":
        try:
            clean_p = await start_number_otp(chat_id, text, purpose="outreach")
            wizard_states[chat_id] = {"mode": "awaiting_add_code", "owner_name": wiz.get("owner_name", sender_name)}
            await event.reply(
                f"📲 <code>{clean_p}</code> 𝗽𝗮𝗿 𝗢𝗧𝗣 𝗯𝗵𝗲𝗷 𝗱𝗶𝘆𝗮 𝗴𝗮𝘆𝗮 𝗵𝗮𝗶.\n𝗧𝗲𝗹𝗲𝗴𝗿𝗮𝗺 𝗺𝗲𝗶𝗻 𝗮𝗮𝘆𝗮 𝗵𝘂𝗮 𝗢𝗧𝗣 𝗰𝗼𝗱𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        except Exception as e:
            wizard_states.pop(chat_id, None)
            await event.reply(f"❌ OTP error: <code>{e}</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))

    elif mode == "awaiting_personal_phone":
        try:
            clean_p = await start_number_otp(chat_id, text, purpose="personal_auto_dm")
            wizard_states[chat_id] = {"mode": "awaiting_add_code", "owner_name": sender_name}
            await event.reply(
                f"📲 <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗜𝗗:</b> <code>{clean_p}</code> 𝗽𝗮𝗿 𝗢𝗧𝗣 𝗯𝗵𝗲𝗷 𝗱𝗶𝘆𝗮 𝗴𝗮𝘆𝗮 𝗵𝗮𝗶.\n𝗢𝗧𝗣 𝗰𝗼𝗱𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                parse_mode="html",
                buttons=bottom_ui_keyboard(chat_id),
            )
        except Exception as e:
            wizard_states.pop(chat_id, None)
            await event.reply(f"❌ OTP error: <code>{e}</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))

    elif mode == "awaiting_add_code":
        sess = pending_logins.get(chat_id)
        if not sess:
            wizard_states.pop(chat_id, None)
            await event.reply("⚠️ 𝗦𝗲𝘀𝘀𝗶𝗼𝗻 𝗲𝘅𝗽𝗶𝗿𝗲 𝗵𝗼 𝗴𝗮𝘆𝗮. 𝗗𝘂𝗯𝗮𝗿𝗮 𝘁𝗿𝘆 𝗸𝗮𝗿𝗲𝗶𝗻.", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        purpose = sess.get("purpose", "outreach")
        owner_nm = wiz.get("owner_name", sender_name)
        try:
            await sess["client"].sign_in(
                phone=sess["phone"],
                code=text.replace(" ", ""),
                phone_code_hash=sess["phone_code_hash"],
            )
            label, session_str = await finalize_account_login(
                chat_id, sess["client"], sess["phone"], purpose=purpose, owner_name=owner_nm
            )
            if purpose == "bot_msg":
                wizard_states[chat_id] = {
                    "mode": "awaiting_botmsg_bot",
                    "phone": sess["phone"],
                    "session": session_str,
                    "account_label": label,
                }
                await event.reply(
                    f"✅ <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗟𝗼𝗴𝗶𝗻 𝗦𝘂𝗰𝗰𝗲𝘀𝘀:</b> <code>{label}</code>\n\n"
                    f"🤖 <b>𝗦𝘁𝗲𝗽 𝟮/𝟰: 𝗕𝗼𝘁 𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻</b>\n"
                    f"𝗝𝗶𝘀 𝗯𝗼𝘁 𝗸𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶 𝘂𝘀𝗸𝗮 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>@Likeandcc8_bot</code>):",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
            elif purpose == "time_data":
                wizard_states[chat_id] = {
                    "mode": "awaiting_timedata_group",
                    "phone": sess["phone"],
                    "session": session_str,
                    "account_label": label,
                }
                await event.reply(
                    f"✅ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝗟𝗼𝗴𝗶𝗻 𝗦𝘂𝗰𝗰𝗲𝘀𝘀:</b> <code>{label}</code>\n\n"
                    f"📍 <b>𝗦𝘁𝗲𝗽 𝟮/𝟰:</b> 𝗚𝗿𝗼𝘂𝗽 𝗜𝗗 𝘆𝗮 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗶𝘀 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗯𝗵𝗲𝗷𝗻𝗮 𝗵𝗮𝗶):",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
            elif purpose == "personal_auto_dm":
                wizard_states.pop(chat_id, None)
                await event.reply(
                    f"✅ <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗜𝗗 𝗟𝗼𝗴𝗴𝗲𝗱 𝗜𝗻:</b> <code>{label}</code>\n"
                    f"• 𝗜𝘀 𝗜𝗗 𝘀𝗲 𝗴𝗿𝗼𝘂𝗽 𝗺𝗲𝗶𝗻 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗻𝗮𝗵𝗶 𝗷𝗮𝘆𝗲𝗴𝗮.\n"
                    f"• 𝗔𝗯 𝗷𝗮𝗯 𝗸𝗼𝗶 𝗶𝘀 𝗽𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗜𝗗 𝗽𝗮𝗿 𝗗𝗠 𝗸𝗮𝗿𝗲𝗴𝗮 𝘁𝗼𝗵 𝘀𝗶𝗿𝗳 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗷𝗮𝘆𝗲𝗴𝗮.",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
            else:
                wizard_states.pop(chat_id, None)
                user_accs_cnt = len(get_owner_outreach_accounts(chat_id))
                await event.reply(
                    f"✅ <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗡𝘂𝗺𝗯𝗲𝗿 𝗔𝗱𝗱𝗲𝗱:</b> <code>{label}</code>\n𝗔𝗮𝗽𝗸𝗲 𝗧𝗼𝘁𝗮𝗹 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗜𝗗𝘀: <b>{user_accs_cnt}</b>",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
                if not is_admin_user(chat_id):
                    await send_log_to_user(
                        ADMIN_CHAT_ID,
                        f"🔔 <b>𝗡𝗲𝘄 𝗨𝘀𝗲𝗿 𝗡𝘂𝗺𝗯𝗲𝗿 𝗔𝗱𝗱𝗲𝗱!</b>\n"
                        f"• <b>𝗨𝘀𝗲𝗿:</b> <b>{owner_nm}</b> (<code>{chat_id}</code>)\n"
                        f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{label}</code> (<code>{sess['phone']}</code>)\n"
                        f"• <i>🗂️ User Data button se control karein</i>",
                    )
        except SessionPasswordNeededError:
            wizard_states[chat_id] = {"mode": "awaiting_add_2fa", "owner_name": owner_nm}
            await event.reply("🔑 𝟮𝗙𝗔 𝗽𝗮𝘀𝘀𝘄𝗼𝗿𝗱 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
        except Exception as e:
            await event.reply(f"❌ Code error: <code>{e}</code>\n𝗦𝗮𝗵𝗶 𝗰𝗼𝗱𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))

    elif mode == "awaiting_add_2fa":
        sess = pending_logins.get(chat_id)
        if not sess:
            wizard_states.pop(chat_id, None)
            return
        purpose = sess.get("purpose", "outreach")
        owner_nm = wiz.get("owner_name", sender_name)
        try:
            await sess["client"].sign_in(password=text)
            label, session_str = await finalize_account_login(
                chat_id, sess["client"], sess["phone"], purpose=purpose, owner_name=owner_nm
            )
            if purpose == "bot_msg":
                wizard_states[chat_id] = {
                    "mode": "awaiting_botmsg_bot",
                    "phone": sess["phone"],
                    "session": session_str,
                    "account_label": label,
                }
                await event.reply(
                    f"✅ <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝟮𝗙𝗔 𝗟𝗼𝗴𝗶𝗻 𝗦𝘂𝗰𝗰𝗲𝘀𝘀:</b> <code>{label}</code>\n\n"
                    f"🤖 <b>𝗦𝘁𝗲𝗽 𝟮/𝟰: 𝗕𝗼𝘁 𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲 𝗕𝗵𝗲𝗷𝗲𝗶𝗻:</b>",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
            elif purpose == "time_data":
                wizard_states[chat_id] = {
                    "mode": "awaiting_timedata_group",
                    "phone": sess["phone"],
                    "session": session_str,
                    "account_label": label,
                }
                await event.reply(
                    f"✅ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮 𝟮𝗙𝗔 𝗟𝗼𝗴𝗶𝗻 𝗦𝘂𝗰𝗰𝗲𝘀𝘀:</b> <code>{label}</code>\n\n"
                    f"📍 <b>𝗦𝘁𝗲𝗽 𝟮/𝟰:</b> 𝗚𝗿𝗼𝘂𝗽 𝗜𝗗 𝘆𝗮 <code>@username</code> 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
            elif purpose == "personal_auto_dm":
                wizard_states.pop(chat_id, None)
                await event.reply(
                    f"✅ <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝟮𝗙𝗔 𝗩𝗲𝗿𝗶𝗳𝗶𝗲𝗱:</b> <code>{label}</code>",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
            else:
                wizard_states.pop(chat_id, None)
                await event.reply(
                    f"✅ <b>𝟮𝗙𝗔 𝗩𝗲𝗿𝗶𝗳𝗶𝗲𝗱 & 𝗔𝗱𝗱𝗲𝗱:</b> <code>{label}</code>",
                    parse_mode="html",
                    buttons=bottom_ui_keyboard(chat_id),
                )
                if not is_admin_user(chat_id):
                    await send_log_to_user(
                        ADMIN_CHAT_ID,
                        f"🔔 <b>𝗡𝗲𝘄 𝗨𝘀𝗲𝗿 𝗡𝘂𝗺𝗯𝗲𝗿 𝗔𝗱𝗱𝗲𝗱!</b>\n"
                        f"• <b>𝗨𝘀𝗲𝗿:</b> <b>{owner_nm}</b> (<code>{chat_id}</code>)\n"
                        f"• <b>𝗡𝘂𝗺𝗯𝗲𝗿:</b> <code>{label}</code> (<code>{sess['phone']}</code>)",
                    )
        except Exception as e:
            await event.reply(f"❌ 2FA error: <code>{e}</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))

    elif mode == "awaiting_outreach_dm_reply":
        prof["outreach_dm_reply_message"] = text
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        await event.reply(
            f"✅ <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗜𝗗 𝗗𝗠 𝗥𝗲𝗽𝗹𝘆 𝗦𝗮𝘃𝗲𝗱!</b>\n"
            f"𝗝𝗮𝗯 𝗮𝗮𝗽𝗸𝗲 𝗴𝗿𝗼𝘂𝗽 𝘄𝗮𝗹𝗲 𝗜𝗗 𝗽𝗮𝗿 𝗸𝗼𝗶 𝗗𝗠 𝗸𝗮𝗿𝗲𝗴𝗮 𝘁𝗼𝗵 𝘆𝗲 𝗿𝗲𝗽𝗹𝘆 𝗷𝗮𝘆𝗲𝗴𝗮:\n<code>{text}</code>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )

    elif mode == "awaiting_personal_dm_msg":
        prof["personal_auto_dm_message"] = text
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        p_info = personal_dm_clients.get(chat_id)
        acc_lbl = p_info["label"] if p_info else "Not Logged In"
        await event.reply(
            f"✅ <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗦𝗮𝘃𝗲𝗱!</b>\n"
            f"• <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗜𝗗:</b> <code>{acc_lbl}</code>\n"
            f"• <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲:</b>\n<code>{text}</code>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )

    elif mode == "awaiting_delete_timer":
        digits = text.strip()
        if not digits.isdigit():
            await event.reply("⚠️ 𝗦𝗶𝗿𝗳 𝘀𝗲𝗰𝗼𝗻𝗱𝘀 𝗺𝗲𝗶𝗻 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>10</code>, <code>30</code>, 𝘆𝗮 <code>0</code>):", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        sec_val = int(digits)
        prof["group_delete_seconds"] = sec_val
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        status_str = f"<b>{sec_val} seconds</b> 𝗯𝗮𝗮𝗱 𝗱𝗲𝗹𝗲𝘁𝗲 𝗵𝗼𝗴𝗮" if sec_val > 0 else "<b>𝗔𝘂𝘁𝗼-𝗗𝗲𝗹𝗲𝘁𝗲 𝗢𝗙𝗙</b>"
        await event.reply(
            f"✅ <b>𝗗𝗲𝗹𝗲𝘁𝗲 𝗧𝗶𝗺𝗲𝗿 𝗨𝗽𝗱𝗮𝘁𝗲𝗱:</b> {status_str}",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )

    elif mode == "awaiting_add_group":
        grp = parse_chat_target(text)
        if grp and grp not in prof["groups"]:
            prof["groups"].append(grp)
            save_all_users_data()
        wizard_states.pop(chat_id, None)
        await event.reply(
            f"✅ <b>𝗚𝗿𝗼𝘂𝗽 𝗔𝗱𝗱𝗲𝗱:</b> <code>{grp}</code>\n𝗔𝗮𝗽𝗸𝗲 𝗧𝗼𝘁𝗮𝗹 𝗚𝗿𝗼𝘂𝗽𝘀: <b>{len(prof['groups'])}</b>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )

    elif mode == "awaiting_daily_limit":
        digits = text.strip()
        if not digits.isdigit() or int(digits) < 1:
            await event.reply("⚠️ 𝗦𝗮𝗵𝗶 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>20</code> 𝘆𝗮 <code>50</code>):", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        new_lim = int(digits)
        prof["daily_limit"] = new_lim
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        await event.reply(f"✅ <b>𝗗𝗠 𝗟𝗶𝗺𝗶𝘁 𝗨𝗽𝗱𝗮𝘁𝗲𝗱:</b> <b>{new_lim}</b>/day", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))

    elif mode == "awaiting_group_reply_limit":
        digits = text.strip()
        if not digits.isdigit() or int(digits) < 1:
            await event.reply("⚠️ 𝗦𝗮𝗵𝗶 𝗻𝘂𝗺𝗯𝗲𝗿 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 <code>20</code> 𝘆𝗮 <code>50</code>):", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        new_glim = int(digits)
        prof["group_reply_daily_limit"] = new_glim
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        await event.reply(f"✅ <b>𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗟𝗶𝗺𝗶𝘁 𝗨𝗽𝗱𝗮𝘁𝗲𝗱:</b> <b>{new_glim}</b>/day", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))

    elif mode == "awaiting_timer_values":
        parts = text.split()
        if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
            await event.reply("⚠️ 𝗗𝗼 𝗻𝘂𝗺𝗯𝗲𝗿𝘀 𝗯𝗵𝗲𝗷𝗲𝗶𝗻, 𝗷𝗮𝗶𝘀𝗲: <code>75 150</code>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        min_d, max_d = int(parts[0]), int(parts[1])
        if min_d < 30 or max_d < min_d:
            await event.reply("⚠️ 𝗠𝗶𝗻 𝗸𝗮𝗺 𝘀𝗲 𝗸𝗮𝗺 𝟯𝟬𝘀 𝗿𝗮𝗸𝗵𝗲𝗶𝗻 𝗮𝘂𝗿 𝗺𝗮𝘅 >= 𝗺𝗶𝗻 𝗵𝗼.", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))
            return
        prof["min_delay"] = min_d
        prof["max_delay"] = max_d
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        await event.reply(f"✅ <b>𝗦𝗲𝗻𝗱 𝗧𝗶𝗺𝗲𝗿 𝗨𝗽𝗱𝗮𝘁𝗲𝗱:</b> <b>{min_d}s – {max_d}s</b>", parse_mode="html", buttons=bottom_ui_keyboard(chat_id))

    elif mode == "awaiting_custom_dm_text":
        prof["custom_dm_message"] = text
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        await event.reply(
            f"✅ <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗨𝗽𝗱𝗮𝘁𝗲𝗱!</b>\n<code>{text}</code>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )

    elif mode == "awaiting_group_reply_text":
        prof["group_reply_message"] = text
        save_all_users_data()
        wizard_states.pop(chat_id, None)
        del_sec = get_delete_timer_seconds(chat_id)
        await event.reply(
            f"✅ <b>𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆 𝗠𝘀𝗴 𝗨𝗽𝗱𝗮𝘁𝗲𝗱 ({del_sec}s auto-delete):</b>\n<code>{text}</code>",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )

    elif mode == "awaiting_admin_broadcast":
        wizard_states.pop(chat_id, None)
        count_sent = await broadcast_admin_message_for_user(chat_id, text)
        await event.reply(
            f"📣 <b>𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗦𝗲𝗻𝘁</b> 𝘁𝗼 <b>{count_sent}</b> / {len(prof['groups'])} 𝗴𝗿𝗼𝘂𝗽𝘀.",
            parse_mode="html",
            buttons=bottom_ui_keyboard(chat_id),
        )


async def send_status_msg(event, uid: int):
    refresh_daily_counter(uid)
    prof = get_user_profile(uid)
    user_accs = get_owner_outreach_accounts(uid)
    user_active = get_owner_active_clients(uid)
    user_saved_ids = get_owner_saved_ids(uid)

    now_ts = datetime.now().timestamp()
    eta_ts = float(live_task_state.get("eta_timestamp") or 0.0)
    next_dm_rem = max(0, int(eta_ts - now_ts)) if eta_ts > now_ts else 0
    dm_lim = int(prof.get("daily_limit", 20))
    grp_lim = int(prof.get("group_reply_daily_limit", 20))
    del_sec = get_delete_timer_seconds(uid)

    if prof.get("paused"):
        state = "⏸️ 𝗣𝗮𝘂𝘀𝗲𝗱"
    elif not user_active:
        state = "🔐 𝗔𝗱𝗱 𝗡𝘂𝗺𝗯𝗲𝗿 𝗣𝗲𝗻𝗱𝗶𝗻𝗴"
    else:
        state = "🟢 𝗥𝘂𝗻𝗻𝗶𝗻𝗴"

    if live_task_state.get("active_owner") == uid and live_task_state.get("active_user") and next_dm_rem > 0:
        acc_txt = f" via <code>{live_task_state['active_account']}</code>" if live_task_state.get("active_account") else ""
        timer_line = f"<b>{next_dm_rem}s</b> mein <code>{live_task_state['active_user']}</code>{acc_txt}"
    elif dm_queue.qsize() > 0:
        timer_line = f"Queue mein {dm_queue.qsize()} user, agla timer shuru ho raha hai"
    else:
        timer_line = "Queue khaali hai (group message ka intezar)"

    dm_today = int(prof.get("today_dm_sent", 0))
    grp_today = int(prof.get("today_group_sent", 0))
    out_st = "🟢 ON" if prof.get("outreach_dm_reply_enabled", True) else "🔴 OFF"
    per_st = "🟢 ON" if prof.get("personal_auto_dm_enabled", True) else "🔴 OFF"
    p_info = personal_dm_clients.get(uid)
    personal_lbl = f"<code>{p_info['label']}</code>" if p_info else "Not Set"
    grp_tags = ", ".join([f"<code>{g}</code>" for g in prof.get("groups", [])])
    active_bot_msgs = len([t for t in bot_message_tasks if int(t.get("owner_id", ADMIN_CHAT_ID)) == int(uid) and t.get("status") == "active"])

    await event.reply(
        f"╔══════════════════════════╗\n"
        f"     📊 <b>𝗩𝗜𝗣 𝗟𝗜𝗩𝗘 𝗦𝗧𝗔𝗧𝗨𝗦</b> 📊\n"
        f"╚══════════════════════════╝\n"
        f"• <b>𝗦𝘁𝗮𝘁𝗲:</b> {state}\n"
        f"• <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗜𝗗𝘀:</b> <b>{len(user_active)}</b>/{len(user_accs)} | <b>𝗜𝗗𝘀:</b> <b>{len(user_saved_ids)}</b>\n"
        f"• <b>𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗗𝗠 𝗥𝗲𝗽𝗹𝘆:</b> {out_st}\n"
        f"• <b>𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗔𝘂𝘁𝗼 𝗗𝗠:</b> {personal_lbl} ({per_st})\n"
        f"• <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲 𝗧𝗮𝘀𝗸𝘀:</b> <b>{active_bot_msgs}</b> Active\n"
        f"• <b>𝗚𝗿𝗼𝘂𝗽𝘀:</b> {grp_tags}\n"
        f"• <b>𝗦𝗲𝗻𝗱 𝗧𝗶𝗺𝗲𝗿:</b> {prof['min_delay']}s – {prof['max_delay']}s | <b>𝗡𝗲𝘅𝘁:</b> {timer_line}\n"
        f"• <b>𝗗𝗠 𝗔𝗮𝗷:</b> <b>{dm_today}</b>/<b>{dm_lim}</b> | <b>𝗥𝗲𝗽𝗹𝘆 𝗔𝗮𝗷:</b> <b>{grp_today}</b>/<b>{grp_lim}</b>\n"
        f"• <b>𝗗𝗲𝗹𝗲𝘁𝗲 𝗧𝗶𝗺𝗲𝗿:</b> <b>{del_sec}s</b>\n"
        f"• <b>𝗚𝗿𝗼𝘂𝗽-𝘄𝗶𝘀𝗲 𝗔𝗮𝗷:</b>\n{format_group_breakdown(uid)}\n"
        f"• <b>𝗤𝘂𝗲𝘂𝗲:</b> {dm_queue.qsize()}\n"
        f"• <b>𝗔𝗰𝘁𝗶𝘃𝗶𝘁𝘆 ({live_task_state['last_updated']}):</b> {live_task_state['last_event']}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━",
        parse_mode="html",
        buttons=bottom_ui_keyboard(uid),
    )


def is_watched_group(chat, owner_id: int) -> bool:
    prof = get_user_profile(owner_id)
    groups = prof.get("groups", [])
    if not chat or not groups:
        return False
    chat_id = getattr(chat, "id", None)
    username = getattr(chat, "username", None)

    for g in groups:
        g_str = str(g).strip()
        if g_str.lstrip("-").isdigit():
            raw_num = int(g_str)
            if chat_id == raw_num or str(chat_id) == g_str.replace("-100", "", 1):
                return True
        else:
            clean_u = g_str.replace("https://t.me/", "").replace("http://t.me/", "").replace("t.me/", "").lstrip("@").lower()
            if username and username.lower() == clean_u:
                return True
    return False


async def send_direct_group_reply(
    owner_id: int,
    user_info: dict,
    preferred_client: TelegramClient,
    preferred_label: str,
) -> tuple[bool, str]:
    refresh_daily_counter(owner_id)
    prof = get_user_profile(owner_id)
    grp_lim = int(prof.get("group_reply_daily_limit", 20))
    if int(prof.get("today_group_sent", 0)) >= grp_lim:
        return False, "Reply Limit Full"

    group_target = user_info.get("chat_id") or parse_chat_target(user_info.get("group", ""))
    reply_msg_id = user_info.get("message_id")
    if not group_target:
        return False, "Invalid Group"

    base_reply_text = get_group_reply_text(owner_id)
    del_sec = get_delete_timer_seconds(owner_id)
    owner_clients = get_owner_active_clients(owner_id)

    candidates = []
    if preferred_client:
        candidates.append((preferred_client, preferred_label))
    for acc in owner_clients.values():
        if acc["client"] is not preferred_client:
            candidates.append((acc["client"], acc["label"]))

    for client_obj, lbl in candidates:
        try:
            final_reply_text = f"{base_reply_text}\n\n📤 𝗦𝗲𝗻𝘁 𝗯𝘆: {lbl}"
            sent_msg = await client_obj.send_message(group_target, final_reply_text, reply_to=reply_msg_id)
            sent_id = getattr(sent_msg, "id", None)
            if sent_id and del_sec > 0:
                asyncio.create_task(delete_group_reply_after_delay(client_obj, group_target, sent_id, del_sec))
            return True, lbl
        except Exception:
            continue
    return False, "Failed"


async def dm_worker():
    rotation_idx_map = {}

    while True:
        user_info = await dm_queue.get()
        owner_id = int(user_info.get("owner_id", ADMIN_CHAT_ID))
        uid = user_info["id"]
        msg_dedup = (owner_id, user_info.get("chat_id"), user_info.get("message_id"))
        queued_msg_keys.discard(msg_dedup)
        sent_key = f"{owner_id}:{uid}"

        try:
            refresh_daily_counter(owner_id)
            prof = get_user_profile(owner_id)
            dm_lim = int(prof.get("daily_limit", 20))
            grp_lim = int(prof.get("group_reply_daily_limit", 20))

            if prof.get("paused", False):
                continue

            already_dm_handled = sent_key in sent_users or sent_key in skipped_users
            dm_available = (not already_dm_handled) and (int(prof.get("today_dm_sent", 0)) < dm_lim)
            grp_available = int(prof.get("today_group_sent", 0)) < grp_lim

            if not dm_available and not grp_available:
                set_live_status(f"[User {owner_id}] DM ({dm_lim}) aur Reply ({grp_lim}) dono limits full")
                continue

            primary_phone = prof.get("dm_reply_account_phone", "")
            raw_clients = list(get_owner_active_clients(owner_id).values())
            clients_list = sorted(
                raw_clients,
                key=lambda item: (0 if item.get("phone") == primary_phone else 1),
            )
            if not clients_list:
                set_live_status(f"[User {owner_id}] Koi outreach account nahi")
                continue

            num_accs = len(clients_list)
            rot_idx = rotation_idx_map.get(owner_id, 0)
            dm_ok = False
            dm_used_client = None
            dm_used_label = ""
            dm_status_note = "Already DM'd" if already_dm_handled else ("DM Limit Full" if not dm_available else "DM Failed")

            if dm_available:
                for attempt_i in range(num_accs):
                    refresh_daily_counter(owner_id)
                    dm_lim = int(prof.get("daily_limit", 20))
                    if int(prof.get("today_dm_sent", 0)) >= dm_lim:
                        dm_status_note = "DM Limit Full"
                        break

                    acc_entry = clients_list[rot_idx % num_accs]
                    rot_idx += 1
                    rotation_idx_map[owner_id] = rot_idx
                    sender_client = acc_entry["client"]
                    sender_label = acc_entry["label"]
                    dm_used_client = sender_client
                    dm_used_label = sender_label

                    delay = random.randint(int(prof["min_delay"]), int(prof["max_delay"]))
                    eta_ts = datetime.now().timestamp() + delay
                    set_live_status(
                        f"{delay}s mein {sender_label} se {user_info['username']} ko DM + Group Reply",
                        active_user=user_info["username"],
                        active_uid=uid,
                        active_group=user_info["group"],
                        active_account=sender_label,
                        active_owner=owner_id,
                        eta_timestamp=eta_ts,
                        total_delay=delay,
                    )
                    await send_log_to_user(
                        owner_id,
                        f"⏱️ <b>𝗧𝗶𝗺𝗲𝗿 ({delay}s):</b> {user_info['name']} ({user_info['username']} / <code>{uid}</code>)\n"
                        f"• 𝗔𝗰𝗰𝗼𝘂𝗻𝘁: <code>{sender_label}</code> | 𝗚𝗿𝗼𝘂𝗽: <code>{user_info['group']}</code>",
                    )

                    await asyncio.sleep(delay)

                    text_to_send = get_dm_message_text(owner_id)
                    target_peer = user_info["username"] if user_info["username"].startswith("@") else uid

                    try:
                        await sender_client.send_message(target_peer, text_to_send)
                        dm_ok = True
                        dm_status_note = f"DM Sent ({sender_label})"
                        break
                    except FloodWaitError as fw:
                        wait_sec = min(int(fw.seconds) + 5, 120)
                        dm_status_note = f"FloodWait ({wait_sec}s)"
                        await asyncio.sleep(wait_sec)
                    except UserPrivacyRestrictedError:
                        dm_status_note = "Privacy Restricted"
                    except Exception as e:
                        dm_status_note = "Spam/Non-Contact Limit" if is_non_contact_limit_error(e) else str(e)[:45]
            else:
                acc_entry = clients_list[rot_idx % num_accs]
                rot_idx += 1
                rotation_idx_map[owner_id] = rot_idx
                dm_used_client = acc_entry["client"]
                dm_used_label = acc_entry["label"]

            # Har message par group reply jayega!
            grp_reply_ok, grp_reply_info = await send_direct_group_reply(
                owner_id, user_info, dm_used_client, dm_used_label
            )
            record_delivery_stats(owner_id, user_info["group"], dm_ok=dm_ok, group_reply_ok=grp_reply_ok)

            if not already_dm_handled:
                if dm_ok:
                    sent_users.add(sent_key)
                    save_json(SENT_FILE, list(sent_users))
                elif dm_available:
                    skipped_users.add(sent_key)
                    save_json(SKIPPED_FILE, list(skipped_users))

            del_sec = get_delete_timer_seconds(owner_id)
            del_note = f" ({del_sec}s delete)" if del_sec > 0 else " (no delete)"
            dm_badge = f"✅ Sent via <code>{dm_used_label}</code>" if dm_ok else f"ℹ️ {dm_status_note}"
            grp_badge = f"✅ Replied via <code>{grp_reply_info}</code>{del_note}" if grp_reply_ok else f"❌ {grp_reply_info}"

            set_live_status(f"Done {user_info['username']} | DM: {'OK' if dm_ok else 'NO'} | Reply: {'OK' if grp_reply_ok else 'NO'}")
            await send_log_to_user(
                owner_id,
                f"📋 <b>𝗥𝗲𝗽𝗼𝗿𝘁:</b> {user_info['name']} ({user_info['username']} / <code>{uid}</code>)\n"
                f"• <b>𝗗𝗠:</b> {dm_badge}\n"
                f"• <b>𝗚𝗿𝗼𝘂𝗽 𝗥𝗲𝗽𝗹𝘆:</b> {grp_badge}\n"
                f"• <b>𝗔𝗮𝗷 𝗗𝗠:</b> <b>{prof['today_dm_sent']}</b>/<b>{dm_lim}</b> | <b>𝗥𝗲𝗽𝗹𝘆:</b> <b>{prof['today_group_sent']}</b>/<b>{grp_lim}</b>",
            )

        finally:
            dm_queue.task_done()


async def run_supervisor():
    global worker_started, time_scheduler_started, bot_msg_scheduler_started
    start_health_server()

    if not worker_started:
        worker_started = True
        asyncio.create_task(dm_worker())

    if not time_scheduler_started:
        time_scheduler_started = True
        asyncio.create_task(time_data_scheduler_loop())

    if not bot_msg_scheduler_started:
        bot_msg_scheduler_started = True
        asyncio.create_task(bot_msg_scheduler_loop())

    while True:
        try:
            if not log_bot.is_connected():
                await log_bot.connect()
            await log_bot.start(bot_token=LOG_BOT_TOKEN)
            await load_all_stored_accounts()

            set_live_status("𝗥𝗲𝗮𝗱𝘆 — /start 𝘀𝗲 𝗩𝗜𝗣 𝗣𝗮𝗻𝗲𝗹 𝗸𝗵𝗼𝗹𝗲𝗶𝗻")

            await send_log_to_user(
                ADMIN_CHAT_ID,
                f"👑 <b>𝗩𝗜𝗣 𝗠𝘂𝗹𝘁𝗶-𝗨𝘀𝗲𝗿 𝗕𝗼𝘁 𝗦𝘁𝗮𝗿𝘁𝗲𝗱!</b>\n"
                f"• 𝗧𝗼𝘁𝗮𝗹 𝗢𝘂𝘁𝗿𝗲𝗮𝗰𝗵 𝗜𝗗𝘀: <b>{len(active_clients)}</b>\n"
                f"• 🗂️ <b>𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮</b>, ⏰ <b>𝗧𝗶𝗺𝗲 𝗗𝗮𝘁𝗮</b> & 🤖 <b>𝗕𝗼𝘁 𝗠𝗲𝘀𝘀𝗮𝗴𝗲</b> Active!",
                also_print=True,
            )

            await log_bot.run_until_disconnected()

        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"[Supervisor Restart] {e}")
            set_live_status(f"Restarting in 10s: {str(e)[:60]}")
            await asyncio.sleep(10)


if __name__ == "__main__":
    try:
        asyncio.run(run_supervisor())
    except KeyboardInterrupt:
        print("Stopped by user.")
