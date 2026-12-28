from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
import sqlite3
import json
import urllib.parse
import secrets
WA_NUMBER = os.getenv("WA_NUMBER", "917249445129")      # bhai ka WhatsApp number (91 ke saath)
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "minar123")  # Render me zarur badlo
DB = os.getenv("DB_PATH", "minar.db")
TOKENS = set()

SEED = """Chicken Starters
Chicken Ajwaini Kabab|0|250
Chicken Pahadi Kabab|0|250
Chicken Tangdi Kabab|0|250
Chicken Hyderabadi Tikka|0|250
Chicken Tandoori|350|600
Chicken Tandoori Platter|0|1000
Chicken Lemon Tandoori|0|600
Chicken Lemon Tikka|0|250
Chicken Afghani Tikka|0|250
Chicken Banjara Tikka|0|250
Chicken Butter Malai Tikka|0|250
Fish Starters
Fish Basa|0|300
Fish Tandoori Tikka|0|350
Surmai Tandoori|0|700
Paplet Tandoori|0|550
Fish Lal Pari Tikka|0|300
Prawns Tandoori Tikka|0|500
Fish Masala Fry|0|150
Fish Koliwada|0|150
Fish Boneless Fry|0|250
Chicken Main Course
Chicken Handi|350|700
Chicken Latpat|350|700
Chicken Curry|0|250
Chicken Masala|0|250
Chicken Do Pyaza|0|250
Butter Chicken|0|250
Chicken Makhmali Handi|0|250
Chicken Kadai|0|250
Chicken Afghani|0|250
Chicken Khyber|0|250
Chicken Laziz|0|250
Chicken Lahori|0|250
Chicken Rara|0|250
Chicken CTR Latpat|0|250
Chicken Murg Musallam|450|800
Chicken Gavran Handi|0|1300
Chicken Kolhapuri|0|200
Chicken Keema|0|200
Chicken Pahadi|0|200
Chicken Thecha Masala|0|200
Chicken Angara|0|250
Fish & Seafood
Fish Curry|180|300
Fish Latpat|0|200
Fish Tikka Masala|0|230
Fish Green Masala|0|180
Fish Thecha|0|180
Fish Kokam Masala|0|200
Prawns Masala|0|600
Prawns Tandoori Masala|0|500
Prawns Kokam Masala|0|400
Paplet Masala|0|650
Paplet Curry|0|500
Paplet Kokam Masala|0|500
Bangda Curry|0|350
Surmai Masala|0|400
Surmai Curry|0|400
Surmai Kokam Masala|0|400
Rice
Jeera Rice|70|120
Chicken Biryani|0|200
Masala Rice|0|120
Roti
Tandoori Roti|0|15
Tandoori Butter Roti|0|20
Tandoori Naan|0|35
Tandoori Butter Naan|0|35
Tandoori Kulcha|0|30
Tandoori Lachha Paratha|0|45
Tandoori Garlic Naan|0|60
Tawa Roti|0|10
Tawa Bhakri|0|20"""

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

def init():
    c = db()
    c.execute("CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, cat TEXT, name TEXT, half INT, full INT, avail INT DEFAULT 1)")
    c.execute("CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, address TEXT, items TEXT, total INT, status TEXT DEFAULT 'pending', at TEXT DEFAULT CURRENT_TIMESTAMP)")
    if not c.execute("SELECT 1 FROM items").fetchone():
        cat = ""
        for line in SEED.splitlines():
            if "|" in line:
                n, h, f = line.split("|"); c.execute("INSERT INTO items(cat,name,half,full) VALUES(?,?,?,?)", (cat, n, int(h), int(f)))
            else: cat = line
    c.commit(); c.close()
init()

app = FastAPI()

class Order(BaseModel):
    name: str; phone: str; address: str; items: list[dict]

class Item(BaseModel):
    cat: str; name: str; half: int = 0; full: int

def admin(x_token: str = Header("")):
    if x_token not in TOKENS: raise HTTPException(401, "Login karo")

@app.get("/api/menu")
def menu():
    c = db(); r = [dict(x) for x in c.execute("SELECT * FROM items WHERE avail=1 ORDER BY id")]; c.close()
    return {"items": r, "wa": WA_NUMBER}

@app.post("/api/orders")
def place(o: Order):
    c = db(); lines, total = [], 0
    for i in o.items:  # price server se lo, client pe bharosa nahi
        row = c.execute("SELECT * FROM items WHERE id=?", (i["id"],)).fetchone()
        if not row: continue
        price = row["half"] if i.get("size") == "half" and row["half"] else row["full"]
        q = max(1, min(int(i.get("qty", 1)), 50)); total += price * q
        sz = f" ({i['size'].title()})" if row["half"] else ""
        lines.append(f"{q} x {row['name']}{sz} = Rs.{price*q}")
    if not lines: raise HTTPException(400, "Cart khali hai")
    c.execute("INSERT INTO orders(name,phone,address,items,total) VALUES(?,?,?,?,?)", (o.name, o.phone, o.address, json.dumps(lines), total))
    oid = c.execute("SELECT last_insert_rowid()").fetchone()[0]; c.commit(); c.close()
    msg = f"*Naya Order #{oid} - Hotel Minar*\n" + "\n".join(lines) + f"\n\n*Total: Rs.{total}*\nNaam: {o.name}\nPhone: {o.phone}\nPata: {o.address}"
    return {"id": oid, "total": total, "wa_url": f"https://wa.me/{WA_NUMBER}?text={urllib.parse.quote(msg)}"}

@app.post("/api/admin/login")
def login(d: dict):
    if d.get("password") != ADMIN_PASSWORD: raise HTTPException(401, "Galat password")
    t = secrets.token_hex(16); TOKENS.add(t); return {"token": t}

@app.get("/api/admin/orders")
def orders(x_token: str = Header("")):
    admin(x_token); c = db(); r = [dict(x) for x in c.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100")]; c.close(); return r

@app.post("/api/admin/orders/{oid}/done")
def done(oid: int, x_token: str = Header("")):
    admin(x_token); c = db(); c.execute("UPDATE orders SET status='done' WHERE id=?", (oid,)); c.commit(); c.close(); return {"ok": 1}

@app.get("/api/admin/items")
def all_items(x_token: str = Header("")):
    admin(x_token); c = db(); r = [dict(x) for x in c.execute("SELECT * FROM items ORDER BY id")]; c.close(); return r

@app.post("/api/admin/items")
def add(i: Item, x_token: str = Header("")):
    admin(x_token); c = db(); c.execute("INSERT INTO items(cat,name,half,full) VALUES(?,?,?,?)", (i.cat, i.name, i.half, i.full)); c.commit(); c.close(); return {"ok": 1}

@app.post("/api/admin/items/{iid}/toggle")
def toggle(iid: int, x_token: str = Header("")):
    admin(x_token); c = db(); c.execute("UPDATE items SET avail=1-avail WHERE id=?", (iid,)); c.commit(); c.close(); return {"ok": 1}

app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "..", "frontend"), html=True))
