import os
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.getenv("DATABASE_URL")

def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

def init_db():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id TEXT PRIMARY KEY,
                    prefix TEXT DEFAULT 'm!',
                    dj_role_id TEXT DEFAULT '',
                    mode_247 BOOLEAN DEFAULT FALSE
                );
            """)
        conn.commit()

def get_guild_settings(guild_id):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM guild_settings WHERE guild_id = %s", (str(guild_id),))
            row = cur.fetchone()
            if not row:
                return {"guild_id": str(guild_id), "prefix": "m!", "dj_role_id": "", "mode_247": False}
            return dict(row)

def save_guild_settings(guild_id, prefix, dj_role_id, mode_247):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO guild_settings (guild_id, prefix, dj_role_id, mode_247)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (guild_id) DO UPDATE SET
                    prefix = EXCLUDED.prefix,
                    dj_role_id = EXCLUDED.dj_role_id,
                    mode_247 = EXCLUDED.mode_247;
            """, (str(guild_id), prefix, dj_role_id, mode_247))
        conn.commit()
