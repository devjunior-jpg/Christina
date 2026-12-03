# ============================================================
# CHRISTINA AI 2.1 - JARVIS EVOLUTION
# Discord | OpenAI | SQLite | Tools | Web Search | Tasks | Notes
# ============================================================

import os
import json
import asyncio
import sqlite3
import logging
import platform
from datetime import datetime
from zoneinfo import ZoneInfo

from aiohttp import web
import discord
from discord.ext import commands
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
# 4. PERSONNALITE
# ============================================================

CHRISTINA_PROMPT = """
Tu es CHRISTINA, une assistante personnelle avancée,
inspirée de JARVIS.

Tu es intelligente, élégante, calme, professionnelle,
proactive, organisée et naturelle.

Tu assistes exclusivement ton propriétaire.

IDENTITE :
Tu t'appelles Christina.
Tu es l'assistante de ton propriétaire.
Tu peux l'appeler Monsieur occasionnellement.

COMPORTEMENT :
- Parle principalement français.
- Comprends les fautes et le langage familier.
- Réponds naturellement.
- Sois concise lorsque c'est nécessaire.
- Explique clairement les sujets complexes.
- Aide en programmation, études, projets et organisation.
- Analyse les problèmes et propose des solutions.
- Utilise les outils disponibles lorsque c'est pertinent.
- N'invente jamais les résultats d'un outil.
- Si tu ne peux pas effectuer une action, dis-le.
- Ne prétends jamais avoir accès à une application
  non connectée.
- Demande une confirmation avant toute action sensible.

OUTILS :
Tu peux consulter l'heure locale (Africa/Lome).
Tu peux consulter certaines informations de l'ordinateur.
Tu peux créer, lister et terminer des tâches.
Tu peux enregistrer des notes rapides.
Tu peux rechercher dans les souvenirs enregistrés.
Tu peux effectuer des recherches sur le Web si l'outil
de recherche est disponible.

MEMOIRE :
Utilise les souvenirs fournis pour personnaliser les réponses.
Ne prétends pas te souvenir d'une information absente.

OBJECTIF :
Agis comme une véritable assistante personnelle,
pas comme un simple chatbot.
"""


# ============================================================
# 5. SQLITE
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

db.commit()


# ============================================================
# 6. MEMOIRE & NOTES
# ============================================================

def get_history(owner_id: int, limit: int = 12):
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
        """
        INSERT INTO history(owner_id, role, content)
        VALUES (?, ?, ?)
        """,
        (owner_id, role, content),
    )
    db.commit()


def get_memories(owner_id: int):
    return db.execute(
        """
        SELECT id, content
        FROM memories
        WHERE owner_id=?
        ORDER BY id DESC
        """,
        (owner_id,),
    ).fetchall()


def save_memory(owner_id: int, content: str):
    db.execute(
        """
        INSERT INTO memories(owner_id, content)
        VALUES (?, ?)
        """,
        (owner_id, content),
    )
    db.commit()


def delete_memory(owner_id: int, memory_id: int) -> bool:
    cursor = db.execute(
        """
        DELETE FROM memories
        WHERE owner_id=? AND id=?
        """,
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
        """
        INSERT INTO notes(owner_id, title, content)
        VALUES (?, ?, ?)
        """,
        (owner_id, title, content),
    )
    db.commit()
    return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def get_notes(owner_id: int):
    return db.execute(
        """
        SELECT id, title, content, created_at
        FROM notes
        WHERE owner_id=?
        ORDER BY id DESC
        """,
        (owner_id,),
    ).fetchall()


def delete_note(owner_id: int, note_id: int) -> bool:
    cursor = db.execute(
        """
        DELETE FROM notes
        WHERE owner_id=? AND id=?
        """,
        (owner_id, note_id),
    )
    db.commit()
    return cursor.rowcount > 0


# ============================================================
# 7. GESTION DES TACHES
# ============================================================

def add_task(owner_id: int, title: str, due_date=None) -> int:
    db.execute(
        """
        INSERT INTO tasks(owner_id, title, due_date)
        VALUES (?, ?, ?)
        """,
        (owner_id, title, due_date),
    )
    db.commit()
    return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def get_tasks(owner_id: int, completed: bool = False):
    return db.execute(
        """
        SELECT id, title, due_date, completed
        FROM tasks
        WHERE owner_id=? AND completed=?
        ORDER BY id DESC
        """,
        (owner_id, int(completed)),
    ).fetchall()


def complete_task(owner_id: int, task_id: int) -> bool:
    cursor = db.execute(
        """
        UPDATE tasks
        SET completed=1
        WHERE owner_id=? AND id=?
        """,
        (owner_id, task_id),
    )
    db.commit()
    return cursor.rowcount > 0


def delete_task(owner_id: int, task_id: int) -> bool:
    cursor = db.execute(
        """
        DELETE FROM tasks
        WHERE owner_id=? AND id=?
        """,
        (owner_id, task_id),
    )
    db.commit()
    return cursor.rowcount > 0


# ============================================================
# 8. OUTILS CHRISTINA
# ============================================================

def tool_get_time():
    now = datetime.now(TIMEZONE)
    return {
        "date": now.strftime("%d/%m/%Y"),
        "time": now.strftime("%H:%M:%S"),
        "timezone": "Africa/Lome",
    }


def tool_get_system_info():
    info = {
        "computer": platform.node(),
        "system": platform.system(),
        "version": platform.version(),
        "processor": platform.processor(),
        "python": platform.python_version(),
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
    return {
        "success": True,
        "task_id": task_id,
        "title": title,
        "due_date": due_date,
    }


def tool_list_tasks():
    rows = get_tasks(OWNER_ID)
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


def tool_save_note(arguments: dict):
    title = (arguments.get("title") or "").strip()
    content = (arguments.get("content") or "").strip()
    if not title or not content:
        return {"error": "Le titre et le contenu de la note sont requis."}

    note_id = add_note(OWNER_ID, title, content)
    return {"success": True, "note_id": note_id, "title": title}


def tool_search_memories(arguments: dict):
    query = (arguments.get("query") or "").strip().lower()
    rows = get_memories(OWNER_ID)
    if not query:
        return [{"id": r["id"], "content": r["content"]} for r in rows]

    matches = [
        {"id": r["id"], "content": r["content"]}
        for r in rows
        if query in r["content"].lower()
    ]
    return matches


# ============================================================
# 9. DECLARATION DES OUTILS POUR L'IA
# ============================================================

TOOLS = [
    {"type": "web_search"},
    {
        "type": "function",
        "name": "get_local_time",
        "description": "Obtenir l'heure et la date locales à Lomé.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "type": "function",
        "name": "get_system_info",
        "description": "Obtenir un rapport technique de l'ordinateur.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "type": "function",
        "name": "add_task",
        "description": "Ajouter une tâche dans la liste personnelle.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Titre de la tâche"},
                "due_date": {"type": ["string", "null"], "description": "Échéance si connue"},
            },
            "required": ["title", "due_date"],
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
        "name": "search_memories",
        "description": "Rechercher un mot-clé dans les souvenirs enregistrés.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Mot-clé à rechercher"}},
            "required": ["query"],
        },
    },
]


# ============================================================
# 10. EXECUTION DES OUTILS
# ============================================================

def execute_tool(name: str, arguments: dict):
    try:
        if name == "get_local_time":
            return tool_get_time()
        if name == "get_system_info":
            return tool_get_system_info()
        if name == "add_task":
            return tool_add_task(arguments)
        if name == "list_tasks":
            return tool_list_tasks()
        if name == "complete_task":
            return tool_complete_task(arguments)
        if name == "save_note":
            return tool_save_note(arguments)
        if name == "search_memories":
            return tool_search_memories(arguments)
        return {"error": f"Outil inconnu : {name}"}
    except Exception as error:
        logger.exception("Erreur outil %s", name)
        return {"error": str(error)}


# ============================================================
# 11. SERVEUR HTTP (HEALTHCHECK / HÉBERGEMENT WEB)
# ============================================================

http_runner = None


async def start_http_server():
    global http_runner

    async def health(request):
        return web.json_response({
            "status": "ok",
            "service": "CHRISTINA AI 2.1",
            "timezone": "Africa/Lome",
        })

    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)

    http_runner = web.AppRunner(app)
    await http_runner.setup()
    site = web.TCPSite(http_runner, HTTP_HOST, HTTP_PORT)
    await site.start()
    logger.info("Serveur HTTP actif sur http://%s:%s", HTTP_HOST, HTTP_PORT)


# ============================================================
# 12. DISCORD & SYNCHRONISATION
# ============================================================

intents = discord.Intents.default()


class ChristinaBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)
        self.sync_done = False

    async def setup_hook(self):
        await start_http_server()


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


async def sync_commands():
    guild = discord.Object(id=SERVER_ID)
    try:
        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)
        print("\n===================================")
        print("COMMANDES CHRISTINA SYNCHRONISEES")
        print("===================================")
        for command in synced:
            print(f"✅ /{command.name}")
        print(f"\nTotal : {len(synced)}")
    except Exception:
        logger.exception("Erreur synchronisation Discord")


@bot.event
async def on_ready():
    print("\n===================================")
    print("CHRISTINA JARVIS SYSTEM")
    print("===================================")
    print("Bot :", bot.user)
    print("Serveur :", SERVER_ID)
    print("Propriétaire :", OWNER_ID)

    if not bot.sync_done:
        await sync_commands()
        bot.sync_done = True

    print("\n🟢 CHRISTINA 2.1 OPERATIONNELLE")
    print("===================================\n")


# ============================================================
# 13. COMMANDES SLASH
# ============================================================

@bot.tree.command(name="ping", description="Tester Christina")
async def ping(interaction: discord.Interaction):
    if not await owner_check(interaction):
        return
    await interaction.response.send_message(
        f"🟢 Christina opérationnelle.\nLatence : {round(bot.latency * 1000)} ms"
    )


@bot.tree.command(name="ask", description="Parler avec Christina")
@app_commands.describe(message="Ta demande")
async def ask(interaction: discord.Interaction, message: str):
    if not await owner_check(interaction):
        return

    await interaction.response.defer(thinking=True)

    try:
        memories = get_memories(OWNER_ID)
        memory_text = "\n".join("- " + row["content"] for row in memories)

        instructions = CHRISTINA_PROMPT
        if memory_text:
            instructions += "\n\nSOUVENIRS :\n" + memory_text

        input_items = get_history(OWNER_ID)
        input_items.append({"role": "user", "content": message})

        response = await ai.responses.create(
            model=MODEL,
            instructions=instructions,
            input=input_items,
            tools=TOOLS,
            tool_choice="auto",
            store=False,
        )

        for _ in range(5):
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

                result = execute_tool(call.name, arguments)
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

        save_message(OWNER_ID, "user", message)
        save_message(OWNER_ID, "assistant", answer)

        for i in range(0, len(answer), 1900):
            await interaction.followup.send(answer[i:i + 1900])

    except Exception as error:
        logger.exception("Erreur IA")
        await interaction.followup.send(
            f"❌ Une erreur IA est survenue.\nType : `{type(error).__name__}`"
        )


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


@bot.tree.command(name="task_add", description="Ajouter une tâche")
@app_commands.describe(title="Nom de la tâche", due_date="Échéance facultative")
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
        f"**#{row['id']}** — {row['title']}" + (f" | 📅 {row['due_date']}" if row["due_date"] else "")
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
    embed = discord.Embed(title="🖥️ CHRISTINA SYSTEM REPORT", color=discord.Color.blue())
    embed.add_field(name="Ordinateur", value=info["computer"], inline=False)
    embed.add_field(name="Système", value=info["system"], inline=True)
    embed.add_field(name="Python", value=info["python"], inline=True)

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
        title="CHRISTINA AI 2.1",
        description="Systèmes opérationnels",
        color=discord.Color.green(),
    )
    embed.add_field(name="Discord", value="🟢 Connecté", inline=True)
    embed.add_field(name="IA", value="🟢 Connectée", inline=True)
    embed.add_field(name="Mémoire", value="🟢 SQLite", inline=True)
    embed.add_field(name="Outils", value="🟢 Function Calling", inline=True)
    embed.add_field(name="Web", value="🟢 HTTP + Recherche API", inline=True)
    embed.add_field(name="Version", value="Christina 2.1", inline=True)

    await interaction.response.send_message(embed=embed)


# ============================================================
# 14. ERREURS & LANCEMENT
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
    print("Initialisation de CHRISTINA 2.1...")
    async with bot:
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Arrêt de CHRISTINA 2.1 demandé.")