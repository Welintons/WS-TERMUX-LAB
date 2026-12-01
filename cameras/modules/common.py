import sqlite3
import ipaddress
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parents[1]
DB = BASE / "data" / "cameras.db"

def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("""
        CREATE TABLE IF NOT EXISTS cameras (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            ip TEXT NOT NULL,
            port INTEGER NOT NULL DEFAULT 554,
            notes TEXT DEFAULT '',
            UNIQUE(ip, port)
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            action TEXT,
            result TEXT
        )
    """)
    con.commit()
    return con

def valid_ip(value):
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False

def record(action, result):
    con = connect()
    con.execute(
        "INSERT INTO history(date, action, result) VALUES (?, ?, ?)",
        (datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
         action, str(result))
    )
    con.commit()
    con.close()

def add_camera(name, ip, port=554, notes=""):
    if not valid_ip(ip):
        return False, "IP inválido"

    con = connect()
    try:
        con.execute(
            "INSERT INTO cameras(name, ip, port, notes) VALUES (?, ?, ?, ?)",
            (name, ip, port, notes)
        )
        con.commit()
        record("CADASTRO", f"{name} - {ip}:{port}")
        return True, "Câmera cadastrada"
    except Exception as e:
        return False, str(e)
    finally:
        con.close()
