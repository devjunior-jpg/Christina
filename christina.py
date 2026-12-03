
# ============================================================
# CHRISTINA AI 2.0 - JARVIS EVOLUTION
# Discord | OpenAI | SQLite | Tools | Web Search | Tasks
# ============================================================

import os
import json
import sqlite3
import logging
import platform
from datetime import datetime
from zoneinfo import ZoneInfo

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

def env_value(name, default=""):
    return os.getenv(name, default).strip()


DISCORD_TOKEN = env_value("DISCORD_TOKEN")
OPENAI_API_KEY = env_value("OPENAI_API_KEY")
MODEL = env_value("MODEL", "gpt-5.5")

SERVER_ID = 1577353461488685148
OWNER_ID = 1577303885935149061

TIMEZONE = ZoneInfo("Africa/Lome")

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN absent du fichier .env")

if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY absent du fichier .env")


# ============================================================
# 2. LOGS
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("CHRISTINA")


# ============================================================
# 3. CLIENT OPENAI
# ============================================================

ai = AsyncOpenAI(
    api_key=OPENAI_API_KEY
)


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
Tu peux consulter l'heure.
Tu peux consulter certaines informations de l'ordinateur.
Tu peux créer, afficher et terminer des tâches.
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

db = sqlite3.connect(
    "data/christina.db",
    check_same_thread=False
)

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

db.commit()


# ============================================================
# 6. MEMOIRE
# ============================================================

def get_history(owner_id, limit=12):

    rows = db.execute("""
        SELECT role, content
        FROM history
        WHERE owner_id=?
        ORDER BY id DESC
        LIMIT ?
    """, (owner_id, limit)).fetchall()

    return [
        {"role": row["role"], "content": row["content"]}
        for row in reversed(rows)
    ]


def save_message(owner_id, role, content):

    db.execute("""
        INSERT INTO history(owner_id, role, content)
        VALUES (?, ?, ?)
    """, (owner_id, role, content))

    db.commit()


def get_memories(owner_id):

    return db.execute("""
        SELECT id, content
        FROM memories
        WHERE owner_id=?
        ORDER BY id DESC
    """, (owner_id,)).fetchall()


def save_memory(owner_id, content):

    db.execute("""
        INSERT INTO memories(owner_id, content)
        VALUES (?, ?)
    """, (owner_id, content))

    db.commit()


def clear_all(owner_id):

    db.execute(
        "DELETE FROM history WHERE owner_id=?",
        (owner_id,)
    )

    db.execute(
        "DELETE FROM memories WHERE owner_id=?",
        (owner_id,)
    )

    db.commit()


# ============================================================
# 7. GESTION DES TACHES
# ============================================================

def add_task(owner_id, title, due_date=None):

    db.execute("""
        INSERT INTO tasks(owner_id, title, due_date)
        VALUES (?, ?, ?)
    """, (owner_id, title, due_date))

    db.commit()

    task_id = db.execute(
        "SELECT last_insert_rowid()"
    ).fetchone()[0]

    return task_id


def get_tasks(owner_id, completed=False):

    return db.execute("""
        SELECT id, title, due_date, completed
        FROM tasks
        WHERE owner_id=? AND completed=?
        ORDER BY id DESC
    """, (owner_id, int(completed))).fetchall()


def complete_task(owner_id, task_id):

    cursor = db.execute("""
        UPDATE tasks
        SET completed=1
        WHERE owner_id=? AND id=?
    """, (owner_id, task_id))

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
        "timezone": "Africa/Lome"
    }


def tool_get_system_info():

    info = {
        "computer": platform.node(),
        "system": platform.system(),
        "version": platform.version(),
        "processor": platform.processor(),
        "python": platform.python_version()
    }

    if psutil:

        info["cpu_usage"] = psutil.cpu_percent(
            interval=0.5
        )

        memory = psutil.virtual_memory()

        info["ram_total_gb"] = round(
            memory.total / (1024 ** 3), 2
        )

        info["ram_used_percent"] = memory.percent

        disk = psutil.disk_usage("/")

        info["disk_used_percent"] = disk.percent

    return info


def tool_add_task(arguments):

    title = arguments.get("title", "").strip()

    if not title:
        return {"error": "Titre de tâche vide."}

    due_date = arguments.get("due_date")

    task_id = add_task(
        OWNER_ID,
        title,
        due_date
    )

    return {
        "success": True,
        "task_id": task_id,
        "title": title,
        "due_date": due_date
    }


def tool_list_tasks():

    rows = get_tasks(OWNER_ID)

    return [
        {
            "id": row["id"],
            "title": row["title"],
            "due_date": row["due_date"],
            "completed": bool(row["completed"])
        }
        for row in rows
    ]


def tool_complete_task(arguments):

    task_id = int(arguments.get("task_id", 0))

    success = complete_task(
        OWNER_ID,
        task_id
    )

    return {
        "success": success,
        "task_id": task_id
    }


# ============================================================
# 9. DECLARATION DES OUTILS POUR L'IA
# ============================================================

TOOLS = [

    {
        "type": "web_search"
    },

    {
        "type": "function",
        "name": "get_local_time",
        "description": "Obtenir l'heure et la date locales à Lomé.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },

    {
        "type": "function",
        "name": "get_system_info",
        "description": "Obtenir un rapport technique de l'ordinateur.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },

    {
        "type": "function",
        "name": "add_task",
        "description": "Ajouter une tâche dans la liste personnelle.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Titre de la tâche"
                },
                "due_date": {
                    "type": ["string", "null"],
                    "description": "Échéance si connue"
                }
            },
            "required": ["title", "due_date"]
        }
    },

    {
        "type": "function",
        "name": "list_tasks",
        "description": "Lister les tâches non terminées.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },

    {
        "type": "function",
        "name": "complete_task",
        "description": "Marquer une tâche comme terminée.",
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "integer",
                    "description": "ID de la tâche"
                }
            },
            "required": ["task_id"]
        }
    }
]


# ============================================================
# 10. EXECUTION DES OUTILS
# ============================================================

def execute_tool(name, arguments):

    try:

        if name == "get_local_time":
            return tool_get_time()

        elif name == "get_system_info":
            return tool_get_system_info()

        elif name == "add_task":
            return tool_add_task(arguments)

        elif name == "list_tasks":
            return tool_list_tasks()

        elif name == "complete_task":
            return tool_complete_task(arguments)

        else:
            return {"error": "Outil inconnu."}

    except Exception as error:

        logger.exception("Erreur outil %s", name)

        return {
            "error": str(error)
        }


# ============================================================
# 11. DISCORD
# ============================================================

intents = discord.Intents.default()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

sync_done = False


def is_owner(interaction):

    return interaction.user.id == OWNER_ID


async def owner_check(interaction):

    if not is_owner(interaction):

        await interaction.response.send_message(
            "⛔ Accès réservé au propriétaire.",
            ephemeral=True
        )

        return False

    return True


# ============================================================
# 12. SYNCHRONISATION
# ============================================================

async def sync_commands():

    guild = discord.Object(
        id=SERVER_ID
    )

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


# ============================================================
# 13. DEMARRAGE
# ============================================================

@bot.event
async def on_ready():

    global sync_done

    print("\n===================================")
    print("CHRISTINA JARVIS SYSTEM")
    print("===================================")

    print("Bot :", bot.user)
    print("Serveur :", SERVER_ID)
    print("Propriétaire :", OWNER_ID)

    if not sync_done:

        await sync_commands()
        sync_done = True

    print("\n🟢 CHRISTINA 2.0 OPERATIONNELLE")
    print("===================================\n")


# ============================================================
# 14. /PING
# ============================================================

@bot.tree.command(
    name="ping",
    description="Tester Christina"
)
async def ping(interaction):

    if not await owner_check(interaction):
        return

    await interaction.response.send_message(
        f"🟢 Christina opérationnelle.\n"
        f"Latence : {round(bot.latency * 1000)} ms"
    )


# ============================================================
# 15. /ASK - IA AVEC OUTILS
# ============================================================

@bot.tree.command(
    name="ask",
    description="Parler avec Christina"
)
@app_commands.describe(
    message="Ta demande"
)
async def ask(interaction, message: str):

    if not await owner_check(interaction):
        return

    await interaction.response.defer(
        thinking=True
    )

    try:

        memories = get_memories(OWNER_ID)

        memory_text = "\n".join(
            "- " + row["content"]
            for row in memories
        )

        instructions = CHRISTINA_PROMPT

        if memory_text:

            instructions += (
                "\n\nSOUVENIRS :\n"
                + memory_text
            )

        input_items = get_history(OWNER_ID)

        input_items.append({
            "role": "user",
            "content": message
        })

        # Première demande à l'IA
        response = await ai.responses.create(
            model=MODEL,
            instructions=instructions,
            input=input_items,
            tools=TOOLS,
            tool_choice="auto",
            store=False
        )

        # Boucle d'utilisation des outils
        for _ in range(5):

            function_calls = [
                item for item in response.output
                if item.type == "function_call"
            ]

            if not function_calls:
                break

            # Ajouter la réponse du modèle
            input_items.extend([
                item.model_dump()
                for item in response.output
            ])

            tool_outputs = []

            for call in function_calls:

                try:

                    arguments = json.loads(
                        call.arguments
                    )

                except json.JSONDecodeError:

                    arguments = {}

                result = execute_tool(
                    call.name,
                    arguments
                )

                tool_outputs.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": json.dumps(
                        result,
                        ensure_ascii=False
                    )
                })

            input_items.extend(tool_outputs)

            # Retour des résultats à l'IA
            response = await ai.responses.create(
                model=MODEL,
                instructions=instructions,
                input=input_items,
                tools=TOOLS,
                tool_choice="auto",
                store=False
            )

        answer = response.output_text

        if not answer:

            answer = "Je n'ai pas obtenu de réponse."

        save_message(
            OWNER_ID,
            "user",
            message
        )

        save_message(
            OWNER_ID,
            "assistant",
            answer
        )

        # Messages Discord de maximum 1900 caractères
        for i in range(0, len(answer), 1900):

            await interaction.followup.send(
                answer[i:i + 1900]
            )

    except Exception as error:

        logger.exception("Erreur IA")

        await interaction.followup.send(
            "❌ Une erreur IA est survenue.\n"
            f"Type : `{type(error).__name__}`"
        )


# ============================================================
# 16. /REMEMBER
# ============================================================

@bot.tree.command(
    name="remember",
    description="Ajouter un souvenir"
)
@app_commands.describe(
    information="Information à retenir"
)
async def remember(interaction, information: str):

    if not await owner_check(interaction):
        return

    save_memory(
        OWNER_ID,
        information
    )

    await interaction.response.send_message(
        "🧠 Souvenir enregistré."
    )


# ============================================================
# 17. /MEMORIES
# ============================================================

@bot.tree.command(
    name="memories",
    description="Voir les souvenirs"
)
async def memories(interaction):

    if not await owner_check(interaction):
        return

    rows = get_memories(OWNER_ID)

    if not rows:

        await interaction.response.send_message(
            "Ma mémoire est vide."
        )

        return

    content = "\n".join(
        f"**{row['id']}** — {row['content']}"
        for row in rows
    )

    chunks = [
        content[i:i + 1900]
        for i in range(0, len(content), 1900)
    ]

    await interaction.response.send_message(
        "🧠 **MEMOIRE CHRISTINA**\n\n" + chunks[0]
    )

    for chunk in chunks[1:]:

        await interaction.followup.send(chunk)


# ============================================================
# 18. /FORGET
# ============================================================

@bot.tree.command(
    name="forget",
    description="Effacer mémoire et historique"
)
async def forget(interaction):

    if not await owner_check(interaction):
        return

    clear_all(OWNER_ID)

    await interaction.response.send_message(
        "🧹 Mémoire et historique effacés."
    )


# ============================================================
# 19. /TASK_ADD
# ============================================================

@bot.tree.command(
    name="task_add",
    description="Ajouter une tâche"
)
@app_commands.describe(
    title="Nom de la tâche",
    due_date="Échéance facultative"
)
async def task_add(
    interaction,
    title: str,
    due_date: str = None
):

    if not await owner_check(interaction):
        return

    task_id = add_task(
        OWNER_ID,
        title,
        due_date
    )

    await interaction.response.send_message(
        f"📋 Tâche ajoutée !\n"
        f"ID : `{task_id}`\n"
        f"Tâche : **{title}**\n"
        f"Échéance : {due_date or 'Non définie'}"
    )


# ============================================================
# 20. /TASKS
# ============================================================

@bot.tree.command(
    name="tasks",
    description="Afficher les tâches"
)
async def tasks(interaction):

    if not await owner_check(interaction):
        return

    rows = get_tasks(OWNER_ID)

    if not rows:

        await interaction.response.send_message(
            "📋 Tu n'as aucune tâche en cours."
        )

        return

    content = "\n".join(
        f"**#{row['id']}** — {row['title']}"
        + (
            f" | 📅 {row['due_date']}"
            if row["due_date"]
            else ""
        )
        for row in rows
    )

    await interaction.response.send_message(
        "📋 **TES TÂCHES**\n\n" + content
    )


# ============================================================
# 21. /TASK_DONE
# ============================================================

@bot.tree.command(
    name="task_done",
    description="Terminer une tâche"
)
@app_commands.describe(
    task_id="ID de la tâche"
)
async def task_done(interaction, task_id: int):

    if not await owner_check(interaction):
        return

    success = complete_task(
        OWNER_ID,
        task_id
    )

    if success:

        await interaction.response.send_message(
            f"✅ Tâche #{task_id} terminée."
        )

    else:

        await interaction.response.send_message(
            "❌ Tâche introuvable."
        )


# ============================================================
# 22. /SYSTEM
# ============================================================

@bot.tree.command(
    name="system",
    description="Rapport de l'ordinateur"
)
async def system(interaction):

    if not await owner_check(interaction):
        return

    info = tool_get_system_info()

    embed = discord.Embed(
        title="🖥️ CHRISTINA SYSTEM REPORT",
        color=discord.Color.blue()
    )

    embed.add_field(
        name="Ordinateur",
        value=info["computer"],
        inline=False
    )

    embed.add_field(
        name="Système",
        value=info["system"],
        inline=True
    )

    embed.add_field(
        name="Python",
        value=info["python"],
        inline=True
    )

    if "cpu_usage" in info:

        embed.add_field(
            name="CPU",
            value=f"{info['cpu_usage']}%",
            inline=True
        )

        embed.add_field(
            name="RAM",
            value=(
                f"{info['ram_used_percent']}% utilisée\n"
                f"{info['ram_total_gb']} GB"
            ),
            inline=True
        )

        embed.add_field(
            name="Disque",
            value=f"{info['disk_used_percent']}% utilisé",
            inline=True
        )

    await interaction.response.send_message(
        embed=embed
    )


# ============================================================
# 23. /STATUS
# ============================================================

@bot.tree.command(
    name="status",
    description="Statut général de Christina"
)
async def status(interaction):

    if not await owner_check(interaction):
        return

    embed = discord.Embed(
        title="CHRISTINA AI 2.0",
        description="Systèmes opérationnels",
        color=discord.Color.green()
    )

    embed.add_field(
        name="Discord",
        value="🟢 Connecté",
        inline=True
    )

    embed.add_field(
        name="IA",
        value="🟢 Connectée",
        inline=True
    )

    embed.add_field(
        name="Mémoire",
        value="🟢 SQLite",
        inline=True
    )

    embed.add_field(
        name="Outils",
        value="🟢 Function Calling",
        inline=True
    )

    embed.add_field(
        name="Web",
        value="🟢 Recherche disponible via API",
        inline=True
    )

    embed.add_field(
        name="Version",
        value="Christina 2.0",
        inline=True
    )

    await interaction.response.send_message(
        embed=embed
    )


# ============================================================
# 24. ERREURS
# ============================================================

@bot.tree.error
async def on_app_command_error(interaction, error):

    logger.exception(
        "Erreur Discord",
        exc_info=error
    )

    message = (
        "❌ Une erreur est survenue "
        "pendant l'exécution de la commande."
    )

    if interaction.response.is_done():

        await interaction.followup.send(
            message,
            ephemeral=True
        )

    else:

        await interaction.response.send_message(
            message,
            ephemeral=True
        )


# ============================================================
# 25. LANCEMENT
# ============================================================

print("Initialisation de CHRISTINA 2.0...")

bot.run(DISCORD_TOKEN)
