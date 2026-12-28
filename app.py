import os
import requests
from urllib.parse import quote
from flask import Flask, redirect, request, session, render_template
from dotenv import load_dotenv
from db import init_db, get_guild_settings, save_guild_settings

load_dotenv()
init_db()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "super_secret_random_key")

CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
BOT_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
REDIRECT_URI = os.getenv("REDIRECT_URI", "").strip()

DISCORD_HOST = "discord.com"
CDN_HOST = "".join(["cdn.", "discordapp", ".com"])
DISCORD_API = f"https://{DISCORD_HOST}/api/v10"
OAUTH_AUTHORIZE = f"https://{DISCORD_HOST}/oauth2/authorize"

BOT_INVITE_BASE = (
    f"{OAUTH_AUTHORIZE}?client_id={CLIENT_ID}"
    "&permissions=3147776&scope=bot%20applications.commands"
)

def has_manage_perm(permissions_int):
    perms = int(permissions_int)
    return (perms & 0x8) == 0x8 or (perms & 0x20) == 0x20

def get_bot_guild_ids():
    res = requests.get(
        f"{DISCORD_API}/users/@me/guilds",
        headers={"Authorization": f"Bot {BOT_TOKEN}"},
    )
    if res.status_code != 200:
        return set()
    return {g["id"] for g in res.json()}

def fetch_user_guilds(access_token):
    headers = {"Authorization": f"Bearer {access_token}"}
    res = requests.get(f"{DISCORD_API}/users/@me/guilds", headers=headers)
    if res.status_code != 200:
        return None
    processed = []
    for g in res.json():
        icon_hash = g.get("icon")
        if icon_hash:
            ext = "gif" if icon_hash.startswith("a_") else "png"
            icon_url = f"https://{CDN_HOST}/icons/{g['id']}/{icon_hash}.{ext}?size=128"
        else:
            icon_url = None
        initials = "".join([w[0] for w in g["name"].split()[:2]]).upper()
        processed.append({
            "id": g["id"],
            "name": g["name"],
            "icon": icon_url,
            "initials": initials,
            "can_manage": has_manage_perm(g.get("permissions", 0)),
        })
    processed.sort(key=lambda x: not x["can_manage"])
    return processed

@app.route("/")
def index():
    access_token = session.get("access_token")
    user = session.get("user")
    if not access_token or not user:
        return render_template("index.html", user=None, guilds=[], invite_base=BOT_INVITE_BASE)

    guilds = fetch_user_guilds(access_token)
    if guilds is None:
        session.clear()
        return render_template("index.html", user=None, guilds=[], invite_base=BOT_INVITE_BASE)

    bot_guilds = get_bot_guild_ids()
    for g in guilds:
        g["bot_in_server"] = g["id"] in bot_guilds

    return render_template("index.html", user=user, guilds=guilds, invite_base=BOT_INVITE_BASE)

@app.route("/login")
def login():
    encoded_redirect = quote(REDIRECT_URI, safe="")
    oauth_url = (
        f"{OAUTH_AUTHORIZE}?client_id={CLIENT_ID}"
        f"&redirect_uri={encoded_redirect}"
        "&response_type=code"
        "&scope=identify%20guilds"
    )
    return redirect(oauth_url)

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
        return f"OAuth login failed: {token_res}", 400

    headers = {"Authorization": f"Bearer {access_token}"}
    user_data = requests.get(f"{DISCORD_API}/users/@me", headers=headers).json()
    avatar_hash = user_data.get("avatar")
    if avatar_hash:
        ext = "gif" if avatar_hash.startswith("a_") else "png"
        avatar_url = f"https://{CDN_HOST}/avatars/{user_data['id']}/{avatar_hash}.{ext}?size=64"
    else:
        avatar_url = f"https://{CDN_HOST}/embed/avatars/0.png"

    session["access_token"] = access_token
    session["user"] = {
        "id": user_data.get("id"),
        "username": user_data.get("username"),
        "avatar": avatar_url,
    }
    return redirect("/")

@app.route("/manage/<guild_id>", methods=["GET", "POST"])
def manage(guild_id):
    access_token = session.get("access_token")
    user = session.get("user")
    if not access_token:
        return redirect("/login")

    guilds = fetch_user_guilds(access_token) or []
    guild = next((g for g in guilds if g["id"] == guild_id), None)
    if not guild or not guild["can_manage"]:
        return "You do not have permission to manage this server.", 403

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
        default_volume = max(1, min(150, int(request.form.get("default_volume", 100))))
        default_filter = request.form.get("default_filter", "none")
        save_guild_settings(guild_id, prefix, dj_role_id, mode_247, default_volume, default_filter)
        saved = True

    settings = get_guild_settings(guild_id)
    return render_template("manage.html", user=user, guild=guild, settings=settings, roles=roles, saved=saved)

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
