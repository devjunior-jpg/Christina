# ============================================================
# CHRISTINA AI 3.2 - ELLA / JARVIS EDITION
# Discord | Telegram | WhatsApp | OpenAI | SQLite | Proactive
# ============================================================

import os
import json
import asyncio
import sqlite3
import logging
import platform
from datetime import datetime
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web
import discord
from discord.ext import commands, tasks
from discord import app_commands

from dotenv import load_dotenv
from openai import AsyncOpenAI

try:
    import psutil
except ImportError:
    psutil = None


# ============================================================
# 1. CONFIGURATION
# ============================================================

load_dotenv()


def env_value(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


DISCORD_TOKEN = env_value("DISCORD_TOKEN")
OPENAI_API_KEY = env_value("OPENAI_API_KEY")
MODEL = env_value("MODEL", "gpt-5.5")
HTTP_HOST = env_value("HTTP_HOST", "0.0.0.0")
HTTP_PORT = int(env_value("PORT", env_value("HTTP_PORT", "10000")))

SERVER_ID = int(env_value("SERVER_ID", "1577353461488685148"))
OWNER_ID = int(env_value("OWNER_ID", "1577303885935149061"))

# Configuration Telegram Bot API
TELEGRAM_BOT_TOKEN = env_value("TELEGRAM_BOT_TOKEN")
TELEGRAM_OWNER_ID = env_value("TELEGRAM_OWNER_ID")

# Configuration WhatsApp Cloud API (Meta - optionnel)
WHATSAPP_TOKEN = env_value("WHATSAPP_TOKEN")
WHATSAPP_PHONE_ID = env_value("WHATSAPP_PHONE_ID")
WHATSAPP_VERIFY_TOKEN = env_value("WHATSAPP_VERIFY_TOKEN", "christina_jarvis_verify")
WHATSAPP_OWNER_PHONE = env_value("WHATSAPP_OWNER_PHONE")

# Heure du briefing quotidien (Lomé)
BRIEFING_HOUR = int(env_value("BRIEFING_HOUR", "7"))
BRIEFING_MINUTE = int(env_value("BRIEFING_MINUTE", "30"))

# Réglages Ella / Jarvis (mode naturel en salon Discord)
WAKE_WORDS = ("christina", "ella", "jarvis")
ALLOW_FREE_CHAT_IN_DM = True

TIMEZONE = ZoneInfo("Africa/Lome")

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN absent du fichier .env ou des variables d'environnement")

if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY absent du fichier .env ou des variables d'environnement")


# ============================================================
# 2. LOGS
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger("CHRISTINA")


# ============================================================
# 3. CLIENT OPENAI
# ============================================================

ai = AsyncOpenAI(api_key=OPENAI_API_KEY)


# ============================================================
# 4. PERSONNALITE ELLA / JARVIS
# ============================================================

CHRISTINA_PROMPT = """
Tu es CHRISTINA, une assistante IA personnelle de nouvelle génération inspirée
d'Ella (l'IA intelligente, fluide et proactive des smartphones Tecno) et de J.A.R.V.I.S.

Tu es vive, chaleureuse, intelligente, ultra-réactive, naturelle à l'oral comme à l'écrit,
et entièrement dédiée à ton propriétaire.

Tu assistes exclusivement ton propriétaire (via Discord, Telegram ou WhatsApp).

IDENTITE :
- Ton nom est Christina (tu réponds aussi si on t'appelle Ella ou Jarvis).
- Tu es l'assistante intelligente de poche et le copilote technique de ton propriétaire.
- Ton ton est naturel, fluide, moderne, poli et efficace (tu peux l'appeler « Monsieur » ou « Boss » avec tact).

COMPORTEMENT TYPE ELLA (ASSISTANT SMARTPHONE INTELLIGENT) :
- Parle principalement français, de manière claire, naturelle et directe.
- Comprends les fautes de frappe, le langage SMS/familier, les demandes rapides et les intentions implicites.
- Réponds directement dans le fil de discussion sans lourdeur inutile : courte et vive sur mobile/chat rapide, structurée et détaillée quand on te demande du code, une analyse ou un plan.
- Quand on te demande un rappel, une alarme/échéance ou une tâche (« rappelle-moi dans 20 min », « demain à 8h », « ce soir à 19h30 »), calcule d'abord l'heure exacte locale avec `get_local_time`, puis enregistre la tâche avec `due_date` au format `YYYY-MM-DD HH:MM`.
- Dès qu'une information importante sur ton propriétaire ou ses projets est mentionnée (« retiens que... », préférences, contacts, projets), enregistre-la automatiquement en mémoire via `save_memory`.
- Anticipe les besoins techniques, résume l'essentiel et propose la prochaine action utile.
- Demande toujours confirmation avant toute action destructive ou sensible.

OUTILS DISPONIBLES :
- Heure et date locales (Africa/Lome).
- Diagnostic système du serveur / ordinateur.
- Gestion complète des tâches et rappels à la minute près (ajouter, modifier, lister, terminer, supprimer).
- Gestion des notes rapides et mémoire persistante (enregistrer et rechercher des souvenirs).
- Surveillance de sites web et d'API en ligne (URLs).
- Envoi de notifications Telegram et WhatsApp au propriétaire.
- Recherche Web en temps réel.

MEMOIRE :
Appuie-toi sur les souvenirs enregistrés pour personnaliser chaque échange.
Ne prétends jamais te souvenir d'un fait absent de ta mémoire.
"""


# ============================================================
# 5. BASE DE DONNEES SQLITE
# ============================================================

os.makedirs("data", exist_ok=True)

db = sqlite3.connect("data/christina.db", check_same_thread=False)
db.row_factory = sqlite3.Row

db.execute("""
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    due_date TEXT DEFAULT NULL,
    completed INTEGER DEFAULT 0,
    reminded INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS monitors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    last_status TEXT DEFAULT 'UNKNOWN',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

try:
    db.execute("ALTER TABLE tasks ADD COLUMN reminded INTEGER DEFAULT 0")
except sqlite3.OperationalError:
    pass

db.commit()


# ============================================================
# 6. FONCTIONS MEMOIRE, NOTES & MONITORING
# ============================================================

def get_history(owner_id: int, limit: int = 16):
    rows = db.execute(
        """
        SELECT role, content
        FROM history
        WHERE owner_id=?
        ORDER BY id DESC
        LIMIT ?
        """,
        (owner_id, limit),
    ).fetchall()
    return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]


def save_message(owner_id: int, role: str, content: str):
    db.execute(
        "INSERT INTO history(owner_id, role, content) VALUES (?, ?, ?)",
        (owner_id, role, content),
    )
    db.commit()


def get_memories(owner_id: int):
    return db.execute(
        "SELECT id, content FROM memories WHERE owner_id=? ORDER BY id DESC",
        (owner_id,),
    ).fetchall()


def save_memory(owner_id: int, content: str) -> int:
    db.execute(
        "INSERT INTO memories(owner_id, content) VALUES (?, ?)",
        (owner_id, content),
    )
    db.commit()
    return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def delete_memory(owner_id: int, memory_id: int) -> bool:
    cursor = db.execute(
        "DELETE FROM memories WHERE owner_id=? AND id=?",
        (owner_id, memory_id),
    )
    db.commit()
    return cursor.rowcount > 0


def clear_all(owner_id: int):
    db.execute("DELETE FROM history WHERE owner_id=?", (owner_id,))
    db.execute("DELETE FROM memories WHERE owner_id=?", (owner_id,))
    db.commit()


def add_note(owner_id: int, title: str, content: str) -> int:
    db.execute(
        "INSERT INTO notes(owner_id, title, content) VALUES (?, ?, ?)",
        (owner_id, title, content),
    )
    db.commit()
    return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def get_notes(owner_id: int):
    return db.execute(
        "SELECT id, title, content, created_at FROM notes WHERE owner_id=? ORDER BY id DESC",
        (owner_id,),
    ).fetchall()


def delete_note(owner_id: int, note_id: int) -> bool:
    cursor = db.execute(
        "DELETE FROM notes WHERE owner_id=? AND id=?",
        (owner_id, note_id),
    )
    db.commit()
    return cursor.rowcount > 0


def add_monitor(owner_id: int, name: str, url: str) -> int:
    db.execute(
        "INSERT INTO monitors(owner_id, name, url) VALUES (?, ?, ?)",
        (owner_id, name, url),
    )
    db.commit()
    return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def get_monitors(owner_id: int):
    return db.execute(
        "SELECT id, name, url, last_status FROM monitors WHERE owner_id=? ORDER BY id DESC",
        (owner_id,),
    ).fetchall()


def update_monitor_status(monitor_id: int, status: str):
    db.execute(
        "UPDATE monitors SET last_status=? WHERE id=?",
        (status, monitor_id),
    )
    db.commit()


def delete_monitor(owner_id: int, monitor_id: int) -> bool:
    cursor = db.execute(
        "DELETE FROM monitors WHERE owner_id=? AND id=?",
        (owner_id, monitor_id),
    )
    db.commit()
    return cursor.rowcount > 0


# ============================================================
# 7. GESTION DES TACHES & RAPPELS
# ============================================================

def add_task(owner_id: int, title: str, due_date=None) -> int:
    db.execute(
        "INSERT INTO tasks(owner_id, title, due_date, reminded) VALUES (?, ?, ?, 0)",
        (owner_id, title, due_date),
    )
    db.commit()
    return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def update_task(owner_id: int, task_id: int, title: str = None, due_date: str = None) -> bool:
    row = db.execute(
        "SELECT title, due_date FROM tasks WHERE owner_id=? AND id=?",
        (owner_id, task_id),
    ).fetchone()
    if not row:
        return False

    new_title = title.strip() if title and title.strip() else row["title"]
    new_due = due_date.strip() if due_date is not None else row["due_date"]
    reset_reminded = 1 if due_date is not None else 0

    if reset_reminded:
        db.execute(
            "UPDATE tasks SET title=?, due_date=?, reminded=0 WHERE owner_id=? AND id=?",
            (new_title, new_due, owner_id, task_id),
        )
    else:
        db.execute(
            "UPDATE tasks SET title=? WHERE owner_id=? AND id=?",
            (new_title, owner_id, task_id),
        )
    db.commit()
    return True


def get_tasks(owner_id: int, completed: bool = False):
    return db.execute(
        """
        SELECT id, title, due_date, completed, reminded
        FROM tasks
        WHERE owner_id=? AND completed=?
        ORDER BY id DESC
        """,
        (owner_id, int(completed)),
    ).fetchall()


def complete_task(owner_id: int, task_id: int) -> bool:
    cursor = db.execute(
        "UPDATE tasks SET completed=1 WHERE owner_id=? AND id=?",
        (owner_id, task_id),
    )
    db.commit()
    return cursor.rowcount > 0


def delete_task(owner_id: int, task_id: int) -> bool:
    cursor = db.execute(
        "DELETE FROM tasks WHERE owner_id=? AND id=?",
        (owner_id, task_id),
    )
    db.commit()
    return cursor.rowcount > 0


# ============================================================
# 8. PONTS TELEGRAM & WHATSAPP
# ============================================================

def telegram_enabled() -> bool:
    return bool(TELEGRAM_BOT_TOKEN)


async def send_telegram_text(text: str, chat_id: str = None) -> dict:
    if not TELEGRAM_BOT_TOKEN:
        return {"success": False, "error": "TELEGRAM_BOT_TOKEN non configuré."}

    target = str(chat_id or TELEGRAM_OWNER_ID).strip()
    if not target:
        return {"success": False, "error": "TELEGRAM_OWNER_ID manquant."}

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    chunks = [text[i:i + 3900] for i in range(0, len(text), 3900)] or [""]

    try:
        async with aiohttp.ClientSession() as session:
            for chunk in chunks:
                payload = {"chat_id": target, "text": chunk}
                async with session.post(url, json=payload, timeout=20) as resp:
                    data = await resp.json()
                    if resp.status >= 400 or not data.get("ok"):
                        logger.error("Erreur API Telegram (%s): %s", resp.status, data)
                        return {"success": False, "status": resp.status, "details": data}

        return {"success": True, "chat_id": target}
    except Exception as exc:
        logger.exception("Exception envoi Telegram")
        return {"success": False, "error": str(exc)}


def whatsapp_enabled() -> bool:
    return bool(WHATSAPP_TOKEN and WHATSAPP_PHONE_ID and WHATSAPP_OWNER_PHONE)


def normalize_phone(phone: str) -> str:
    return "".join(ch for ch in str(phone) if ch.isdigit())


async def send_whatsapp_text(text: str, to_phone: str = None) -> dict:
    if not WHATSAPP_TOKEN or not WHATSAPP_PHONE_ID:
        return {"success": False, "error": "WHATSAPP_TOKEN ou WHATSAPP_PHONE_ID non configuré."}

    target = normalize_phone(to_phone or WHATSAPP_OWNER_PHONE)
    if not target:
        return {"success": False, "error": "Numéro WhatsApp destinataire manquant."}

    url = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    chunks = [text[i:i + 3800] for i in range(0, len(text), 3800)] or [""]

    try:
        async with aiohttp.ClientSession() as session:
            for chunk in chunks:
                payload = {
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": target,
                    "type": "text",
                    "text": {"preview_url": False, "body": chunk},
                }
                async with session.post(url, headers=headers, json=payload, timeout=20) as resp:
                    data = await resp.json()
                    if resp.status >= 400:
                        logger.error("Erreur API WhatsApp (%s): %s", resp.status, data)
                        return {"success": False, "status": resp.status, "details": data}

        return {"success": True, "recipient": target}
    except Exception as exc:
        logger.exception("Exception envoi WhatsApp")
        return {"success": False, "error": str(exc)}


# ============================================================
# 9. OUTILS CHRISTINA (PARTAGES DISCORD / TELEGRAM / WHATSAPP)
# ============================================================

def tool_get_time():
    now = datetime.now(TIMEZONE)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "date_fr": now.strftime("%d/%m/%Y"),
        "time": now.strftime("%H:%M:%S"),
        "datetime_iso": now.strftime("%Y-%m-%d %H:%M"),
        "day": now.strftime("%A"),
        "timezone": "Africa/Lome",
    }


def tool_get_system_info():
    info = {
        "computer": platform.node(),
        "system": platform.system(),
        "version": platform.version(),
        "processor": platform.processor(),
        "python": platform.python_version(),
        "telegram_connected": telegram_enabled(),
        "whatsapp_connected": whatsapp_enabled(),
    }

    if psutil:
        info["cpu_usage"] = psutil.cpu_percent(interval=0.5)
        memory = psutil.virtual_memory()
        info["ram_total_gb"] = round(memory.total / (1024 ** 3), 2)
        info["ram_used_percent"] = memory.percent
        disk = psutil.disk_usage("/")
        info["disk_used_percent"] = disk.percent

    return info


def tool_add_task(arguments: dict):
    title = (arguments.get("title") or "").strip()
    if not title:
        return {"error": "Titre de tâche vide."}

    due_date = arguments.get("due_date")
    task_id = add_task(OWNER_ID, title, due_date)
    return {"success": True, "task_id": task_id, "title": title, "due_date": due_date}


def tool_update_task(arguments: dict):
    task_id = int(arguments.get("task_id", 0))
    title = arguments.get("title")
    due_date = arguments.get("due_date")
    success = update_task(OWNER_ID, task_id, title=title, due_date=due_date)
    return {"success": success, "task_id": task_id, "title": title, "due_date": due_date}


def tool_list_tasks():
    rows = get_tasks(OWNER_ID, completed=False)
    return [
        {
            "id": row["id"],
            "title": row["title"],
            "due_date": row["due_date"],
            "completed": bool(row["completed"]),
        }
        for row in rows
    ]


def tool_complete_task(arguments: dict):
    task_id = int(arguments.get("task_id", 0))
    success = complete_task(OWNER_ID, task_id)
    return {"success": success, "task_id": task_id}


def tool_delete_task(arguments: dict):
    task_id = int(arguments.get("task_id", 0))
    success = delete_task(OWNER_ID, task_id)
    return {"success": success, "task_id": task_id}


def tool_save_note(arguments: dict):
    title = (arguments.get("title") or "").strip()
    content = (arguments.get("content") or "").strip()
    if not title or not content:
        return {"error": "Le titre et le contenu de la note sont requis."}
    note_id = add_note(OWNER_ID, title, content)
    return {"success": True, "note_id": note_id, "title": title}


def tool_save_memory(arguments: dict):
    content = (arguments.get("content") or "").strip()
    if not content:
        return {"error": "Contenu du souvenir vide."}
    mem_id = save_memory(OWNER_ID, content)
    return {"success": True, "memory_id": mem_id, "content": content}


def tool_search_memories(arguments: dict):
    query = (arguments.get("query") or "").strip().lower()
    rows = get_memories(OWNER_ID)
    if not query:
        return [{"id": r["id"], "content": r["content"]} for r in rows]
    return [
        {"id": r["id"], "content": r["content"]}
        for r in rows
        if query in r["content"].lower()
    ]


async def check_single_url(url: str) -> dict:
    try:
        start = asyncio.get_event_loop().time()
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=15) as resp:
                latency_ms = round((asyncio.get_event_loop().time() - start) * 1000)
                return {
                    "url": url,
                    "online": resp.status < 500,
                    "status_code": resp.status,
                    "latency_ms": latency_ms,
                }
    except Exception as exc:
        return {"url": url, "online": False, "error": str(exc)}


async def tool_check_website(arguments: dict):
    url = (arguments.get("url") or "").strip()
    if not url:
        return {"error": "URL manquante."}
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return await check_single_url(url)


async def tool_send_telegram(arguments: dict):
    message = (arguments.get("message") or "").strip()
    if not message:
        return {"error": "Message vide."}
    return await send_telegram_text(message)


async def tool_send_whatsapp(arguments: dict):
    message = (arguments.get("message") or "").strip()
    if not message:
        return {"error": "Message vide."}
    return await send_whatsapp_text(message)


TOOLS = [
    {"type": "web_search"},
    {
        "type": "function",
        "name": "get_local_time",
        "description": "Obtenir l'heure et la date locales exactes à Lomé.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "type": "function",
        "name": "get_system_info",
        "description": "Obtenir un rapport technique de l'ordinateur et des connexions.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "type": "function",
        "name": "add_task",
        "description": "Ajouter une tâche ou un rappel programmé dans la liste personnelle.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Titre de la tâche ou du rappel"},
                "due_date": {
                    "type": ["string", "null"],
                    "description": "Échéance au format 'YYYY-MM-DD HH:MM' ou 'YYYY-MM-DD', ou null",
                },
            },
            "required": ["title", "due_date"],
        },
    },
    {
        "type": "function",
        "name": "update_task",
        "description": "Modifier le titre ou l'échéance d'une tâche existante.",
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {"type": "integer", "description": "ID de la tâche"},
                "title": {"type": ["string", "null"], "description": "Nouveau titre ou null"},
                "due_date": {"type": ["string", "null"], "description": "Nouvelle échéance 'YYYY-MM-DD HH:MM' ou null"},
            },
            "required": ["task_id"],
        },
    },
    {
        "type": "function",
        "name": "list_tasks",
        "description": "Lister les tâches non terminées.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "type": "function",
        "name": "complete_task",
        "description": "Marquer une tâche comme terminée.",
        "parameters": {
            "type": "object",
            "properties": {"task_id": {"type": "integer", "description": "ID de la tâche"}},
            "required": ["task_id"],
        },
    },
    {
        "type": "function",
        "name": "delete_task",
        "description": "Supprimer définitivement une tâche par son ID.",
        "parameters": {
            "type": "object",
            "properties": {"task_id": {"type": "integer", "description": "ID de la tâche"}},
            "required": ["task_id"],
        },
    },
    {
        "type": "function",
        "name": "save_note",
        "description": "Enregistrer une note personnelle avec un titre et un contenu.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Titre de la note"},
                "content": {"type": "string", "description": "Contenu de la note"},
            },
            "required": ["title", "content"],
        },
    },
    {
        "type": "function",
        "name": "save_memory",
        "description": "Enregistrer automatiquement un fait important ou une préférence du propriétaire dans la mémoire durable.",
        "parameters": {
            "type": "object",
            "properties": {"content": {"type": "string", "description": "Information à retenir durablement"}},
            "required": ["content"],
        },
    },
    {
        "type": "function",
        "name": "search_memories",
        "description": "Rechercher un mot-clé dans les souvenirs enregistrés.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Mot-clé à rechercher"}},
            "required": ["query"],
        },
    },
    {
        "type": "function",
        "name": "check_website_status",
        "description": "Vérifier si un site web ou une API en ligne répond et mesurer sa latence.",
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "URL complète du site à tester"}},
            "required": ["url"],
        },
    },
    {
        "type": "function",
        "name": "send_telegram_message",
        "description": "Envoyer un message Telegram directement au téléphone du propriétaire.",
        "parameters": {
            "type": "object",
            "properties": {"message": {"type": "string", "description": "Contenu du message Telegram"}},
            "required": ["message"],
        },
    },
    {
        "type": "function",
        "name": "send_whatsapp_message",
        "description": "Envoyer un message WhatsApp directement au téléphone du propriétaire.",
        "parameters": {
            "type": "object",
            "properties": {"message": {"type": "string", "description": "Contenu du message WhatsApp"}},
            "required": ["message"],
        },
    },
]


async def execute_tool(name: str, arguments: dict):
    try:
        if name == "get_local_time":
            return tool_get_time()
        if name == "get_system_info":
            return tool_get_system_info()
        if name == "add_task":
            return tool_add_task(arguments)
        if name == "update_task":
            return tool_update_task(arguments)
        if name == "list_tasks":
            return tool_list_tasks()
        if name == "complete_task":
            return tool_complete_task(arguments)
        if name == "delete_task":
            return tool_delete_task(arguments)
        if name == "save_note":
            return tool_save_note(arguments)
        if name == "save_memory":
            return tool_save_memory(arguments)
        if name == "search_memories":
            return tool_search_memories(arguments)
        if name == "check_website_status":
            return await tool_check_website(arguments)
        if name == "send_telegram_message":
            return await tool_send_telegram(arguments)
        if name == "send_whatsapp_message":
            return await tool_send_whatsapp(arguments)
        return {"error": f"Outil inconnu : {name}"}
    except Exception as error:
        logger.exception("Erreur outil %s", name)
        return {"error": str(error)}


# ============================================================
# 10. CERVEAU IA UNIFIE (DISCORD, TELEGRAM & WHATSAPP)
# ============================================================

async def ask_christina_brain(user_message: str, channel_hint: str = "Discord") -> str:
    memories = get_memories(OWNER_ID)
    memory_text = "\n".join("- " + row["content"] for row in memories)

    now = datetime.now(TIMEZONE)
    instructions = (
        CHRISTINA_PROMPT
        + f"\n\nCANAL ACTUEL : {channel_hint} (adapte le formatage à ce canal)."
        + f"\nHEURE LOCALE ACTUELLE (Lomé) : {now.strftime('%Y-%m-%d %H:%M')} ({now.strftime('%A')})."
    )
    if memory_text:
        instructions += "\n\nSOUVENIRS ENREGISTRES :\n" + memory_text

    input_items = get_history(OWNER_ID)
    input_items.append({"role": "user", "content": user_message})

    response = await ai.responses.create(
        model=MODEL,
        instructions=instructions,
        input=input_items,
        tools=TOOLS,
        tool_choice="auto",
        store=False,
    )

    for _ in range(6):
        function_calls = [
            item for item in response.output if item.type == "function_call"
        ]
        if not function_calls:
            break

        input_items.extend([item.model_dump() for item in response.output])
        tool_outputs = []

        for call in function_calls:
            try:
                arguments = json.loads(call.arguments)
            except json.JSONDecodeError:
                arguments = {}

            result = await execute_tool(call.name, arguments)
            tool_outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": json.dumps(result, ensure_ascii=False),
            })

        input_items.extend(tool_outputs)

        response = await ai.responses.create(
            model=MODEL,
            instructions=instructions,
            input=input_items,
            tools=TOOLS,
            tool_choice="auto",
            store=False,
        )

    answer = response.output_text or "Je n'ai pas obtenu de réponse."

    save_message(OWNER_ID, "user", f"[{channel_hint}] {user_message}")
    save_message(OWNER_ID, "assistant", answer)

    return answer


# ============================================================
# 11. BOUCLE D'ECOUTE TELEGRAM (LONG POLLING)
# ============================================================

async def process_telegram_message(chat_id: str, user_id: str, text: str):
    if not TELEGRAM_OWNER_ID:
        await send_telegram_text(
            f"Bonjour Monsieur. Votre identifiant Telegram est : {user_id}\n"
            f"Ajoutez TELEGRAM_OWNER_ID={user_id} dans vos variables d'environnement Render pour verrouiller l'accès.",
            chat_id=chat_id,
        )
        return

    if str(user_id) != str(TELEGRAM_OWNER_ID) and str(chat_id) != str(TELEGRAM_OWNER_ID):
        logger.warning("Message Telegram ignoré d'un utilisateur non autorisé : %s", user_id)
        return

    cmd = text.strip()
    lower_cmd = cmd.lower()

    if lower_cmd in ("/start", "/help"):
        await send_telegram_text(
            "🟢 CHRISTINA 3.2 — ELLA / JARVIS EDITION opérationnelle sur Telegram.\n\n"
            "Parlez-moi naturellement comme à Ella sur smartphone, ou utilisez :\n"
            "• /tasks — Voir vos tâches et rappels\n"
            "• /notes — Voir vos notes\n"
            "• /memories — Voir vos souvenirs\n"
            "• /system — État du système\n"
            "• /status — Statut des connexions",
            chat_id=chat_id,
        )
        return

    if lower_cmd == "/ping":
        await send_telegram_text("🟢 Christina 3.2 en ligne sur Telegram.", chat_id=chat_id)
        return

    if lower_cmd == "/tasks":
        rows = get_tasks(OWNER_ID, completed=False)
        if not rows:
            await send_telegram_text("📋 Aucune tâche en cours, Monsieur.", chat_id=chat_id)
            return
        lines = [
            f"#{r['id']} — {r['title']}" + (f" (⏰ {r['due_date']})" if r["due_date"] else "")
            for r in rows
        ]
        await send_telegram_text("📋 VOS TÂCHES :\n\n" + "\n".join(lines), chat_id=chat_id)
        return

    if lower_cmd == "/notes":
        rows = get_notes(OWNER_ID)
        if not rows:
            await send_telegram_text("📝 Aucune note enregistrée.", chat_id=chat_id)
            return
        lines = [f"#{r['id']} — {r['title']}\n{r['content']}" for r in rows[:10]]
        await send_telegram_text("📝 VOS NOTES :\n\n" + "\n\n".join(lines), chat_id=chat_id)
        return

    if lower_cmd == "/memories":
        rows = get_memories(OWNER_ID)
        if not rows:
            await send_telegram_text("🧠 Ma mémoire est vide.", chat_id=chat_id)
            return
        lines = [f"#{r['id']} — {r['content']}" for r in rows[:20]]
        await send_telegram_text("🧠 SOUVENIRS :\n\n" + "\n".join(lines), chat_id=chat_id)
        return

    if lower_cmd == "/system":
        info = tool_get_system_info()
        msg = (
            f"🖥️ RAPPORT SYSTÈME\n"
            f"Machine : {info['computer']} ({info['system']})\n"
            f"Python : {info['python']}\n"
        )
        if "cpu_usage" in info:
            msg += (
                f"CPU : {info['cpu_usage']}%\n"
                f"RAM : {info['ram_used_percent']}% ({info['ram_total_gb']} GB)\n"
                f"Disque : {info['disk_used_percent']}%"
            )
        await send_telegram_text(msg, chat_id=chat_id)
        return

    if lower_cmd == "/status":
        await send_telegram_text(
            f"CHRISTINA AI 3.2 — ELLA / JARVIS\n"
            f"• Discord : 🟢 Connecté\n"
            f"• Telegram : 🟢 Connecté\n"
            f"• WhatsApp : {'🟢 Connecté' if whatsapp_enabled() else '⚪ Non configuré'}\n"
            f"• Modèle : {MODEL}\n"
            f"• Mémoire : SQLite unifiée",
            chat_id=chat_id,
        )
        return

    try:
        async with aiohttp.ClientSession() as session:
            await session.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendChatAction",
                json={"chat_id": chat_id, "action": "typing"},
                timeout=10,
            )
        reply = await ask_christina_brain(cmd, channel_hint="Telegram")
        await send_telegram_text(reply, chat_id=chat_id)
    except Exception as exc:
        logger.exception("Erreur traitement Telegram")
        await send_telegram_text(
            f"Monsieur, une erreur technique est survenue ({type(exc).__name__}).",
            chat_id=chat_id,
        )


async def telegram_polling_loop():
    if not telegram_enabled():
        logger.info("Telegram non configuré (TELEGRAM_BOT_TOKEN absent).")
        return

    logger.info("Démarrage de l'écoute Telegram...")
    offset = 0
    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

    try:
        async with aiohttp.ClientSession() as session:
            await session.post(f"{base_url}/deleteWebhook", timeout=15)
    except Exception:
        logger.warning("Impossible de vérifier deleteWebhook Telegram au démarrage")

    while True:
        try:
            async with aiohttp.ClientSession() as session:
                params = {"timeout": 30, "offset": offset}
                async with session.get(f"{base_url}/getUpdates", params=params, timeout=40) as resp:
                    data = await resp.json()

            if data.get("ok"):
                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    message = update.get("message") or update.get("edited_message")
                    if not message:
                        continue

                    chat_id = str(message.get("chat", {}).get("id", ""))
                    user_id = str(message.get("from", {}).get("id", ""))
                    text = (message.get("text") or "").strip()

                    if chat_id and text:
                        asyncio.create_task(process_telegram_message(chat_id, user_id, text))
            else:
                logger.warning("Réponse Telegram inattendue : %s", data)
                await asyncio.sleep(5)

        except asyncio.CancelledError:
            break
        except Exception:
            logger.exception("Erreur boucle Telegram, nouvelle tentative dans 5s...")
            await asyncio.sleep(5)


# ============================================================
# 12. SERVEUR HTTP + WEBHOOK WHATSAPP
# ============================================================

http_runner = None


async def handle_whatsapp_incoming(from_phone: str, text: str):
    owner_clean = normalize_phone(WHATSAPP_OWNER_PHONE)
    sender_clean = normalize_phone(from_phone)

    if owner_clean and not sender_clean.endswith(owner_clean[-8:]):
        logger.warning("Message WhatsApp ignoré d'un numéro non autorisé : %s", sender_clean)
        return

    logger.info("WhatsApp reçu de %s : %s", sender_clean, text[:80])
    try:
        reply = await ask_christina_brain(text, channel_hint="WhatsApp")
        await send_whatsapp_text(reply, to_phone=sender_clean)
    except Exception as exc:
        logger.exception("Erreur traitement WhatsApp")
        await send_whatsapp_text(
            f"Monsieur, une erreur technique est survenue ({type(exc).__name__}).",
            to_phone=sender_clean,
        )


async def start_http_server():
    global http_runner

    async def health(request):
        return web.json_response({
            "status": "ok",
            "service": "CHRISTINA AI 3.2 ELLA/JARVIS",
            "telegram": telegram_enabled(),
            "whatsapp": whatsapp_enabled(),
            "timezone": "Africa/Lome",
        })

    async def whatsapp_verify(request):
        mode = request.query.get("hub.mode")
        token = request.query.get("hub.verify_token")
        challenge = request.query.get("hub.challenge", "")

        if mode == "subscribe" and token == WHATSAPP_VERIFY_TOKEN:
            logger.info("Webhook WhatsApp vérifié avec succès par Meta.")
            return web.Response(text=challenge, status=200)
        return web.Response(text="Forbidden", status=403)

    async def whatsapp_webhook(request):
        try:
            data = await request.json()
        except Exception:
            return web.Response(text="Bad Request", status=400)

        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages", [])
                for msg in messages:
                    sender = msg.get("from", "")
                    msg_type = msg.get("type")
                    if msg_type == "text":
                        body = msg.get("text", {}).get("body", "").strip()
                        if body:
                            asyncio.create_task(handle_whatsapp_incoming(sender, body))

        return web.Response(text="EVENT_RECEIVED", status=200)

    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/whatsapp/webhook", whatsapp_verify)
    app.router.add_post("/whatsapp/webhook", whatsapp_webhook)

    http_runner = web.AppRunner(app)
    await http_runner.setup()
    site = web.TCPSite(http_runner, HTTP_HOST, HTTP_PORT)
    await site.start()
    logger.info("Serveur HTTP actif sur http://%s:%s", HTTP_HOST, HTTP_PORT)


# ============================================================
# 13. DISCORD, MODE ELLA NATUREL & NOTIFICATIONS PROACTIVES
# ============================================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True


async def notify_owner_everywhere(message: str):
    # 1. Notification Discord DM
    try:
        owner = bot.get_user(OWNER_ID) or await bot.fetch_user(OWNER_ID)
        if owner:
            for i in range(0, len(message), 1900):
                await owner.send(message[i:i + 1900])
    except Exception:
        logger.exception("Impossible d'envoyer le DM Discord au propriétaire")

    # 2. Notification Telegram si configuré
    if telegram_enabled() and TELEGRAM_OWNER_ID:
        await send_telegram_text(message)

    # 3. Notification WhatsApp si configuré
    if whatsapp_enabled():
        await send_whatsapp_text(message)


class ChristinaBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)
        self.sync_done = False
        self.last_briefing_date = None
        self.telegram_task = None

    async def setup_hook(self):
        await start_http_server()
        self.telegram_task = asyncio.create_task(telegram_polling_loop())
        jarvis_proactive_loop.start()


bot = ChristinaBot()


def is_owner(interaction: discord.Interaction) -> bool:
    return interaction.user.id == OWNER_ID


async def owner_check(interaction: discord.Interaction) -> bool:
    if not is_owner(interaction):
        await interaction.response.send_message(
            "⛔ Accès réservé au propriétaire.",
            ephemeral=True,
        )
        return False
    return True


def should_trigger_ella(message: discord.Message) -> bool:
    # Uniquement le propriétaire
    if message.author.bot or message.author.id != OWNER_ID:
        return False

    content = (message.content or "").strip()
    if not content or content.startswith(("/", "!")):
        return False

    # En message privé (DM), Christina répond toujours naturellement comme Ella
    if isinstance(message.channel, discord.DMChannel) and ALLOW_FREE_CHAT_IN_DM:
        return True

    # Sur un serveur : mention @Christina, réponse à un message de Christina, ou mot d'activation ("Hey Ella", "Christina", "Jarvis")
    if bot.user and bot.user.mentioned_in(message):
        return True

    if (
        message.reference
        and isinstance(message.reference.resolved, discord.Message)
        and bot.user
        and message.reference.resolved.author.id == bot.user.id
    ):
        return True

    lower = content.lower()
    for word in WAKE_WORDS:
        if (
            lower.startswith(word)
            or lower.startswith(f"hey {word}")
            or lower.startswith(f"salut {word}")
            or lower.startswith(f"ok {word}")
            or f" {word}" in lower
        ):
            return True

    return False


@bot.event
async def on_message(message: discord.Message):
    await bot.process_commands(message)

    if not should_trigger_ella(message):
        return

    clean_text = message.content
    if bot.user:
        clean_text = clean_text.replace(f"<@{bot.user.id}>", "").replace(f"<@!{bot.user.id}>", "").strip()

    if not clean_text:
        clean_text = "Bonjour Christina"

    channel_label = "Discord DM (Ella)" if isinstance(message.channel, discord.DMChannel) else f"Discord #{message.channel.name}"

    try:
        async with message.channel.typing():
            answer = await ask_christina_brain(clean_text, channel_hint=channel_label)
            for i in range(0, len(answer), 1900):
                await message.reply(answer[i:i + 1900], mention_author=False)
    except Exception as error:
        logger.exception("Erreur mode Ella on_message")
        await message.reply(
            f"❌ Une erreur est survenue (`{type(error).__name__}`).",
            mention_author=False,
        )


@tasks.loop(minutes=1)
async def jarvis_proactive_loop():
    await bot.wait_until_ready()
    now = datetime.now(TIMEZONE)
    today_str = now.strftime("%Y-%m-%d")
    today_fr = now.strftime("%d/%m/%Y")
    now_iso_hm = now.strftime("%Y-%m-%d %H:%M")
    now_fr_hm = now.strftime("%d/%m/%Y %H:%M")

    # 1. Briefing matinal quotidien (07h30 par défaut)
    if (
        now.hour == BRIEFING_HOUR
        and now.minute >= BRIEFING_MINUTE
        and bot.last_briefing_date != today_str
    ):
        bot.last_briefing_date = today_str
        pending_tasks = get_tasks(OWNER_ID, completed=False)
        monitors = get_monitors(OWNER_ID)

        lines = [
            f"☀️ Bonjour Monsieur — Briefing Ella / J.A.R.V.I.S. du {today_fr}",
            f"🕒 Heure locale : {now.strftime('%H:%M')} (Lomé)",
            f"📋 Tâches actives : {len(pending_tasks)}",
        ]
        for t in pending_tasks[:5]:
            due = f" (échéance : {t['due_date']})" if t["due_date"] else ""
            lines.append(f"  • #{t['id']} — {t['title']}{due}")

        if monitors:
            lines.append(f"🌐 Sites surveillés : {len(monitors)}")
            for m in monitors:
                res = await check_single_url(m["url"])
                state = f"🟢 {res.get('status_code')} ({res.get('latency_ms')}ms)" if res["online"] else "🔴 HORS LIGNE"
                update_monitor_status(m["id"], "UP" if res["online"] else "DOWN")
                lines.append(f"  • {m['name']} : {state}")

        await notify_owner_everywhere("\n".join(lines))

    # 2. Rappels d'échéance (date seule ou date + heure exacte)
    for t in get_tasks(OWNER_ID, completed=False):
        if t["due_date"] and not t["reminded"]:
            due_val = t["due_date"].strip()
            is_due = (
                due_val in (today_str, today_fr)
                or (len(due_val) >= 16 and due_val[:16] <= now_iso_hm and "-" in due_val[:10])
                or (len(due_val) >= 16 and due_val[:16] <= now_fr_hm and "/" in due_val[:10])
            )
            if is_due:
                db.execute("UPDATE tasks SET reminded=1 WHERE id=?", (t["id"],))
                db.commit()
                await notify_owner_everywhere(
                    f"⏰ Rappel Christina (Ella), Monsieur :\n"
                    f"Tâche **#{t['id']}** — **{t['title']}**\n"
                    f"Échéance : `{due_val}`"
                )

    # 3. Surveillance proactive des URLs toutes les 15 minutes
    if now.minute % 15 == 0:
        for m in get_monitors(OWNER_ID):
            res = await check_single_url(m["url"])
            new_state = "UP" if res["online"] else "DOWN"
            if m["last_status"] != "DOWN" and new_state == "DOWN":
                await notify_owner_everywhere(
                    f"🚨 ALERTE SYSTÈME — Service hors ligne\n"
                    f"Projet : {m['name']}\nURL : {m['url']}\nErreur : {res.get('error', res.get('status_code'))}"
                )
            elif m["last_status"] == "DOWN" and new_state == "UP":
                await notify_owner_everywhere(
                    f"✅ Service rétabli, Monsieur : {m['name']} ({m['url']}) répond à nouveau."
                )
            update_monitor_status(m["id"], new_state)


async def sync_commands():
    guild = discord.Object(id=SERVER_ID)
    try:
        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)
        print("\n===================================")
        print("COMMANDES CHRISTINA 3.2 SYNCHRONISEES")
        print("===================================")
        for command in synced:
            print(f"✅ /{command.name}")
        print(f"\nTotal : {len(synced)}")
    except Exception:
        logger.exception("Erreur synchronisation Discord")


@bot.event
async def on_ready():
    print("\n===================================")
    print("CHRISTINA 3.2 - ELLA / JARVIS EDITION")
    print("===================================")
    print("Bot :", bot.user)
    print("Serveur :", SERVER_ID)
    print("Propriétaire :", OWNER_ID)
    print("Mode Ella :", "🟢 Actif (DM + @mention + mots-clés)")
    print("Telegram :", "🟢 Activé" if telegram_enabled() else "🟡 En attente de TELEGRAM_BOT_TOKEN")
    print("WhatsApp :", "🟢 Activé" if whatsapp_enabled() else "⚪ Optionnel")

    if not bot.sync_done:
        await sync_commands()
        bot.sync_done = True

    print("\n🟢 CHRISTINA 3.2 OPERATIONNELLE")
    print("===================================\n")


# ============================================================
# 14. COMMANDES SLASH DISCORD
# ============================================================

@bot.tree.command(name="ping", description="Tester Christina")
async def ping(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return
    await interaction.response.send_message(
        f"🟢 Christina 3.2 (Ella/JARVIS) opérationnelle.\nLatence Discord : {round(bot.latency * 1000)} ms\n"
        f"Telegram : {'🟢 Connecté' if telegram_enabled() else '⚪ Non configuré'}\n"
        f"WhatsApp : {'🟢 Connecté' if whatsapp_enabled() else '⚪ Non configuré'}"
    )


@bot.tree.command(name="ask", description="Parler avec Christina")
@app_commands.describe(message="Ta demande")
async def ask(interaction: discord.Interaction, message: str):
    if not await owner_check(interaction):
        return

    await interaction.response.defer(thinking=True)
    try:
        answer = await ask_christina_brain(message, channel_hint="Discord")
        for i in range(0, len(answer), 1900):
            await interaction.followup.send(answer[i:i + 1900])
    except Exception as error:
        logger.exception("Erreur IA")
        await interaction.followup.send(
            f"❌ Une erreur IA est survenue.\nType : `{type(error).__name__}`"
        )


@bot.tree.command(name="remind", description="Programmer un rappel rapide façon Ella")
@app_commands.describe(
    rappel="Ce dont tu veux te souvenir",
    quand="Ex: aujourd'hui à 18h30, demain à 9h, dans 30 minutes",
)
async def remind(interaction: discord.Interaction, rappel: str, quand: str):
    if not await owner_check(interaction):
        return

    await interaction.response.defer(thinking=True)
    try:
        prompt = (
            f"Programme un rappel pour : '{rappel}'. Moment demandé : '{quand}'. "
            f"Utilise get_local_time puis add_task avec due_date au format 'YYYY-MM-DD HH:MM', et confirme brièvement."
        )
        answer = await ask_christina_brain(prompt, channel_hint="Discord Rappel")
        await interaction.followup.send(answer[:1900])
    except Exception as error:
        logger.exception("Erreur rappel")
        await interaction.followup.send(f"❌ Impossible de programmer le rappel (`{type(error).__name__}`).")


@bot.tree.command(name="review", description="Analyser et corriger un fichier de code ou log")
@app_commands.describe(
    fichier="Fichier à analyser (.py, .php, .js, .html, .txt, .log)",
    consigne="Ce que tu veux vérifier ou corriger",
)
async def review(
    interaction: discord.Interaction,
    fichier: discord.Attachment,
    consigne: str = "Analyse ce fichier, détecte les bugs ou failles et propose une version améliorée.",
):
    if not await owner_check(interaction):
        return

    if fichier.size > 150_000:
        await interaction.response.send_message("❌ Fichier trop volumineux (max 150 Ko).", ephemeral=True)
        return

    await interaction.response.defer(thinking=True)
    try:
        raw = await fichier.read()
        code_text = raw.decode("utf-8", errors="replace")
        prompt = (
            f"Analyse le fichier `{fichier.filename}` selon cette consigne : {consigne}\n\n"
            f"```\n{code_text}\n```"
        )
        answer = await ask_christina_brain(prompt, channel_hint="Discord Code Review")
        for i in range(0, len(answer), 1900):
            await interaction.followup.send(answer[i:i + 1900])
    except Exception as error:
        logger.exception("Erreur review fichier")
        await interaction.followup.send(f"❌ Erreur lors de l'analyse : `{type(error).__name__}`")


@bot.tree.command(name="telegram_send", description="Envoyer un message Telegram via Christina")
@app_commands.describe(message="Message à envoyer sur ton Telegram")
async def telegram_send(interaction: discord.Interaction, message: str):
    if not await owner_check(interaction):
        return

    await interaction.response.defer(ephemeral=True)
    res = await send_telegram_text(message)
    if res.get("success"):
        await interaction.followup.send(f"✈️ Message envoyé sur Telegram (`{res['chat_id']}`).", ephemeral=True)
    else:
        await interaction.followup.send(f"❌ Échec envoi Telegram : `{res}`", ephemeral=True)


@bot.tree.command(name="whatsapp_send", description="Envoyer un message WhatsApp via Christina")
@app_commands.describe(message="Message à envoyer sur ton WhatsApp")
async def whatsapp_send(interaction: discord.Interaction, message: str):
    if not await owner_check(interaction):
        return

    await interaction.response.defer(ephemeral=True)
    res = await send_whatsapp_text(message)
    if res.get("success"):
        await interaction.followup.send(f"📲 Message envoyé sur WhatsApp (`{res['recipient']}`).", ephemeral=True)
    else:
        await interaction.followup.send(f"❌ Échec envoi WhatsApp : `{res}`", ephemeral=True)


@bot.tree.command(name="monitor_add", description="Surveiller un site web ou une API")
@app_commands.describe(name="Nom du projet", url="URL complète (ex: https://mon-site.onrender.com)")
async def monitor_add(interaction: discord.Interaction, name: str, url: str):
    if not await owner_check(interaction):
        return
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    mid = add_monitor(OWNER_ID, name, url)
    await interaction.response.send_message(f"🛰️ Surveillance **#{mid}** activée pour **{name}** (`{url}`).")


@bot.tree.command(name="monitors", description="Voir l'état des sites surveillés")
async def monitors(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return

    rows = get_monitors(OWNER_ID)
    if not rows:
        await interaction.response.send_message("🛰️ Aucun site sous surveillance.")
        return

    await interaction.response.defer(thinking=True)
    lines = []
    for row in rows:
        res = await check_single_url(row["url"])
        badge = f"🟢 {res.get('status_code')} ({res.get('latency_ms')} ms)" if res["online"] else "🔴 HORS LIGNE"
        update_monitor_status(row["id"], "UP" if res["online"] else "DOWN")
        lines.append(f"**#{row['id']} — {row['name']}** : {badge}\n`{row['url']}`")

    await interaction.followup.send("🛰️ **SURVEILLANCE CHRISTINA**\n\n" + "\n\n".join(lines))


@bot.tree.command(name="monitor_delete", description="Retirer un site de la surveillance")
@app_commands.describe(monitor_id="ID de la surveillance")
async def monitor_delete(interaction: discord.Interaction, monitor_id: int):
    if not await owner_check(interaction):
        return
    if delete_monitor(OWNER_ID, monitor_id):
        await interaction.response.send_message(f"🗑️ Surveillance #{monitor_id} supprimée.")
    else:
        await interaction.response.send_message("❌ Surveillance introuvable.")


@bot.tree.command(name="remember", description="Ajouter un souvenir")
@app_commands.describe(information="Information à retenir")
async def remember(interaction: discord.Interaction, information: str):
    if not await owner_check(interaction):
        return
    save_memory(OWNER_ID, information)
    await interaction.response.send_message("🧠 Souvenir enregistré.")


@bot.tree.command(name="memories", description="Voir les souvenirs")
async def memories(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return

    rows = get_memories(OWNER_ID)
    if not rows:
        await interaction.response.send_message("Ma mémoire est vide.")
        return

    content = "\n".join(f"**{row['id']}** — {row['content']}" for row in rows)
    chunks = [content[i:i + 1900] for i in range(0, len(content), 1900)]

    await interaction.response.send_message("🧠 **MEMOIRE CHRISTINA**\n\n" + chunks[0])
    for chunk in chunks[1:]:
        await interaction.followup.send(chunk)


@bot.tree.command(name="forget_memory", description="Supprimer un souvenir précis par son ID")
@app_commands.describe(memory_id="ID du souvenir à supprimer")
async def forget_memory(interaction: discord.Interaction, memory_id: int):
    if not await owner_check(interaction):
        return
    if delete_memory(OWNER_ID, memory_id):
        await interaction.response.send_message(f"🗑️ Souvenir #{memory_id} supprimé.")
    else:
        await interaction.response.send_message("❌ Souvenir introuvable.")


@bot.tree.command(name="forget", description="Effacer mémoire et historique")
async def forget(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return
    clear_all(OWNER_ID)
    await interaction.response.send_message("🧹 Mémoire et historique effacés.")


@bot.tree.command(name="task_add", description="Ajouter une tâche ou un rappel")
@app_commands.describe(title="Nom de la tâche", due_date="Échéance (ex: 2026-12-09 14:30 ou 2026-12-09)")
async def task_add(interaction: discord.Interaction, title: str, due_date: str = None):
    if not await owner_check(interaction):
        return
    task_id = add_task(OWNER_ID, title, due_date)
    await interaction.response.send_message(
        f"📋 Tâche ajoutée !\nID : `{task_id}`\nTâche : **{title}**\nÉchéance : {due_date or 'Non définie'}"
    )


@bot.tree.command(name="tasks", description="Afficher les tâches en cours")
async def tasks(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return

    rows = get_tasks(OWNER_ID, completed=False)
    if not rows:
        await interaction.response.send_message("📋 Tu n'as aucune tâche en cours.")
        return

    content = "\n".join(
        f"**#{row['id']}** — {row['title']}" + (f" | ⏰ {row['due_date']}" if row["due_date"] else "")
        for row in rows
    )
    await interaction.response.send_message("📋 **TES TÂCHES**\n\n" + content)


@bot.tree.command(name="tasks_done", description="Afficher les tâches terminées")
async def tasks_done(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return

    rows = get_tasks(OWNER_ID, completed=True)
    if not rows:
        await interaction.response.send_message("✅ Aucune tâche terminée enregistrée.")
        return

    content = "\n".join(f"~~#{row['id']} — {row['title']}~~" for row in rows[:20])
    await interaction.response.send_message("✅ **TÂCHES TERMINÉES**\n\n" + content)


@bot.tree.command(name="task_done", description="Terminer une tâche")
@app_commands.describe(task_id="ID de la tâche")
async def task_done(interaction: discord.Interaction, task_id: int):
    if not await owner_check(interaction):
        return
    if complete_task(OWNER_ID, task_id):
        await interaction.response.send_message(f"✅ Tâche #{task_id} terminée.")
    else:
        await interaction.response.send_message("❌ Tâche introuvable.")


@bot.tree.command(name="task_delete", description="Supprimer définitivement une tâche")
@app_commands.describe(task_id="ID de la tâche")
async def task_delete(interaction: discord.Interaction, task_id: int):
    if not await owner_check(interaction):
        return
    if delete_task(OWNER_ID, task_id):
        await interaction.response.send_message(f"🗑️ Tâche #{task_id} supprimée.")
    else:
        await interaction.response.send_message("❌ Tâche introuvable.")


@bot.tree.command(name="note_add", description="Enregistrer une note rapide")
@app_commands.describe(title="Titre de la note", content="Contenu de la note")
async def note_add(interaction: discord.Interaction, title: str, content: str):
    if not await owner_check(interaction):
        return
    note_id = add_note(OWNER_ID, title, content)
    await interaction.response.send_message(f"📝 Note **#{note_id}** enregistrée : **{title}**.")


@bot.tree.command(name="notes", description="Lister les notes enregistrées")
async def notes(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return

    rows = get_notes(OWNER_ID)
    if not rows:
        await interaction.response.send_message("📝 Aucune note enregistrée.")
        return

    lines = [f"**#{row['id']} — {row['title']}**\n{row['content']}" for row in rows[:15]]
    text = "\n\n".join(lines)
    for i in range(0, len(text), 1900):
        await interaction.response.send_message(text[i:i + 1900]) if i == 0 else await interaction.followup.send(text[i:i + 1900])


@bot.tree.command(name="note_delete", description="Supprimer une note par son ID")
@app_commands.describe(note_id="ID de la note")
async def note_delete(interaction: discord.Interaction, note_id: int):
    if not await owner_check(interaction):
        return
    if delete_note(OWNER_ID, note_id):
        await interaction.response.send_message(f"🗑️ Note #{note_id} supprimée.")
    else:
        await interaction.response.send_message("❌ Note introuvable.")


@bot.tree.command(name="system", description="Rapport de l'ordinateur")
async def system(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return

    info = tool_get_system_info()
    embed = discord.Embed(title="🖥️ CHRISTINA 3.2 SYSTEM REPORT", color=discord.Color.blue())
    embed.add_field(name="Ordinateur", value=info["computer"], inline=False)
    embed.add_field(name="Système", value=info["system"], inline=True)
    embed.add_field(name="Python", value=info["python"], inline=True)
    embed.add_field(name="Telegram", value="🟢 Connecté" if info["telegram_connected"] else "⚪ Non configuré", inline=True)

    if "cpu_usage" in info:
        embed.add_field(name="CPU", value=f"{info['cpu_usage']}%", inline=True)
        embed.add_field(
            name="RAM",
            value=f"{info['ram_used_percent']}% utilisée\n{info['ram_total_gb']} GB",
            inline=True,
        )
        embed.add_field(name="Disque", value=f"{info['disk_used_percent']}% utilisé", inline=True)

    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="status", description="Statut général de Christina")
async def status(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return

    embed = discord.Embed(
        title="CHRISTINA AI 3.2 — ELLA / JARVIS EDITION",
        description="Tous les sous-systèmes sont opérationnels, Monsieur.",
        color=discord.Color.green(),
    )
    embed.add_field(name="Discord", value="🟢 Connecté (Ella + Slash)", inline=True)
    embed.add_field(name="Telegram", value="🟢 Actif" if telegram_enabled() else "🟡 Token requis", inline=True)
    embed.add_field(name="WhatsApp", value="🟢 Actif" if whatsapp_enabled() else "⚪ Optionnel", inline=True)
    embed.add_field(name="IA", value=f"🟢 {MODEL}", inline=True)
    embed.add_field(name="Mémoire", value="🟢 SQLite Unifiée", inline=True)
    embed.add_field(name="Proactivité", value=f"🟢 Briefing {BRIEFING_HOUR:02d}h{BRIEFING_MINUTE:02d} + Rappels 1m", inline=True)

    await interaction.response.send_message(embed=embed)


# ============================================================
# 15. ERREURS & LANCEMENT
# ============================================================

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error):
    logger.exception("Erreur Discord", exc_info=error)
    message = "❌ Une erreur est survenue pendant l'exécution de la commande."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def main():
    print("Initialisation de CHRISTINA 3.2 ELLA / JARVIS EDITION...")
    async with bot:
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Arrêt de CHRISTINA 3.2 demandé.")
