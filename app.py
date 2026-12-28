import os
import requests
from flask import Flask, redirect, request, session, render_template
from dotenv import load_dotenv
from db import init_db, get_guild_settings, save_guild_settings

load_dotenv()
init_db()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "super_secret_random_key")

CLIENT_ID = os.getenv("DISCORD_CLIENT_ID")
CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET")
BOT_TOKEN = os.getenv("DISCORD_TOKEN")
REDIRECT_URI = os.getenv("REDIRECT_URI")

DISCORD_API = "https://discord.com"
BOT_INVITE_BASE = f"https://discord.com{CLIENT_ID}&permissions=3147776&scope=bot%20applications.commands"

def has_manage_perm(permissions_int):
    perms = int(permissions_int)
    return (perms & 0x8) == 0x8 or (perms & 0x20) == 0x20

def get_bot_guild_ids():
    """Fetch IDs of all servers the bot is currently in."""
    res = requests.get(
        f"{DISCORD_API}/users/@me/guilds",
        headers={"Authorization": f"Bot {BOT_TOKEN}"},
    )
    if res.status_code != 200:
        return set()
    return {g["id"] for g in res.json()}

@app.route("/")
def index():
    user = session.get("user")
    guilds = session.get("guilds", [])
    bot_guilds = get_bot_guild_ids() if user else set()

    for g in guilds:
        g["bot_in_server"] = g["id"] in bot_guilds

    return render_template("index.html", user=user, guilds=guilds, invite_base=BOT_INVITE_BASE)

@app.route("/login")
def login():
    return redirect(
        f"https://discord.com{CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}&response_type=code&scope=identify%20guilds"
    )

@app.route("/callback")
def callback():
    code = request.args.get("code")
    if not code:
        return redirect("/")

    token_res = requests.post(
        f"{DISCORD_API}/oauth2/token",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    ).json()

    access_token = token_res.get("access_token")
    if not access_token:
        return "OAuth login failed.", 400

    headers = {"Authorization": f"Bearer {access_token}"}
    user_data = requests.get(f"{DISCORD_API}/users/@me", headers=headers).json()
    guilds_data = requests.get(f"{DISCORD_API}/users/@me/guilds", headers=headers).json()

    processed = []
    for g in guilds_data:
        icon_url = (
            f"https://discordapp.com{g['id']}/{g['icon']}.png"
            if g.get("icon")
            else "https://discordapp.com"
        )
        processed.append({
            "id": g["id"],
            "name": g["name"],
            "icon": icon_url,
            "can_manage": has_manage_perm(g.get("permissions", 0)),
        })

    processed.sort(key=lambda x: not x["can_manage"])
    session["user"] = user_data
    session["guilds"] = processed
    return redirect("/")

@app.route("/manage/<guild_id>", methods=["GET", "POST"])
def manage(guild_id):
    if "user" not in session:
        return redirect("/login")

    # Verify user actually has Manage Server permission for this guild_id
    user_guilds = {g["id"]: g for g in session.get("guilds", [])}
    guild = user_guilds.get(guild_id)
    if not guild or not guild["can_manage"]:
        return "You do not have permission to manage this server.", 403

    # Fetch server roles using Bot Token so user can pick a DJ Role from a dropdown
    roles_res = requests.get(
        f"{DISCORD_API}/guilds/{guild_id}/roles",
        headers={"Authorization": f"Bot {BOT_TOKEN}"},
    )
    roles = [r for r in roles_res.json() if r["name"] != "@everyone"] if roles_res.status_code == 200 else []

    saved = False
    if request.method == "POST":
        prefix = request.form.get("prefix", "m!").strip() or "m!"
        dj_role_id = request.form.get("dj_role_id", "")
        mode_247 = request.form.get("mode_247") == "on"
        save_guild_settings(guild_id, prefix, dj_role_id, mode_247)
        saved = True

    settings = get_guild_settings(guild_id)
    return render_template("manage.html", guild=guild, settings=settings, roles=roles, saved=saved)

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
