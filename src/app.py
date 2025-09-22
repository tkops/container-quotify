#!/usr/bin/env python3
from datetime import datetime
import os
import logging
from urllib.parse import parse_qs
from bson import ObjectId
from flask import Flask, request, redirect, url_for, render_template_string, abort
from pymongo import MongoClient, ASCENDING

USER = os.getenv("MONGO_AUTH_USER", "")
PWD = os.getenv("MONGO_AUTH_PWD", "")
HOST = os.getenv("MONGO_SERVICE_HOST", "localhost")
PORT = int(os.getenv("MY_MONGO_PORT", "27017"))
DBQS = os.getenv("MONGO_DATABASE", "quotesdb")  # z.B. "quotify?authMechanism=SCRAM-SHA-256&authSource=admin"

if "?" in DBQS:
    DB_NAME, qs = DBQS.split("?", 1)
    q = parse_qs(qs)
    AUTH_MECH = (q.get("authMechanism", [None])[0]) or None
    AUTH_SRC  = (q.get("authSource", [None])[0]) or None
else:
    DB_NAME = DBQS
    AUTH_MECH = None
    AUTH_SRC  = None

app = Flask(__name__)

class _NoHealthzFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return "/healthz" not in msg  # True -> loggen; False -> unterdrücken

logging.getLogger("werkzeug").addFilter(_NoHealthzFilter())
logging.getLogger("werkzeug.serving").addFilter(_NoHealthzFilter())

client = MongoClient(
    host=HOST,
    port=PORT,
    username=USER or None,
    password=PWD or None,
    authSource=AUTH_SRC,
    authMechanism=AUTH_MECH,
    uuidRepresentation="standard",
    serverSelectionTimeoutMS=2000,
    connectTimeoutMS=2000,
)
db = client[DB_NAME]
col = db["quotes"]
col.create_index([("created_at", ASCENDING)])

TEMPLATE = """
<!doctype html><html lang="de"><head><meta charset="utf-8">
<title>Quotify · Zitate</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
 body{font-family:system-ui,Segoe UI,Roboto,Arial,sans-serif;max-width:780px;margin:2rem auto;padding:0 1rem}
 header{display:flex;justify-content:space-between;align-items:center;gap:1rem}
 form{display:grid;gap:.5rem;margin:1rem 0}
 textarea{width:100%;min-height:6rem}
 input,textarea,button{font:inherit;padding:.5rem;border:1px solid #ccc;border-radius:.5rem}
 .quote{padding:1rem;border:1px solid #eee;border-radius:.75rem;margin:.5rem 0}
 .meta{color:#666;font-size:.9rem}
 .row{display:flex;gap:.5rem;flex-wrap:wrap}
 a.button{border:1px solid #ccc;border-radius:.5rem;padding:.4rem .7rem;text-decoration:none;color:inherit}
 .actions{display:inline-flex;gap:.5rem;align-items:center;margin-left:.5rem}
 button.danger{border-color:#d33}
</style></head><body>
<header>
  <h1>📝 Quotify</h1>
  <nav class="row">
    <a class="button" href="{{ url_for('index') }}">Liste</a>
    <a class="button" href="{{ url_for('add') }}">Neu</a>
  </nav>
</header>

{% if view == "list" %}
  {% if quotes %}
    {% for q in quotes %}
      <div class="quote">
        <div>„{{ q.text|e }}“{% if q.author %} — <strong>{{ q.author|e }}</strong>{% endif %}</div>
        <div class="meta">
          {{ q.created_at.strftime('%Y-%m-%d %H:%M') }} ·
          <a href="{{ url_for('detail', oid=q._id|string) }}">Details</a>
          <span class="actions">
            <form method="post" action="{{ url_for('delete', oid=q._id|string) }}" onsubmit="return confirm('Eintrag wirklich löschen?');">
              <button type="submit" class="danger">Löschen</button>
            </form>
          </span>
        </div>
      </div>
    {% endfor %}
  {% else %}
    <p>Noch keine Zitate.</p>
  {% endif %}
{% elif view == "detail" and quote %}
  <div class="quote">
    <div>„{{ quote.text|e }}“{% if quote.author %} — <strong>{{ quote.author|e }}</strong>{% endif %}</div>
    <div class="meta">ID: {{ oid }} · Erstellt: {{ quote.created_at.strftime('%Y-%m-%d %H:%M:%S') }}</div>
  </div>
{% elif view == "add" %}
  <form method="post" action="{{ url_for('add') }}">
    <label for="text">Zitat*</label>
    <textarea id="text" name="text" required maxlength="10000" placeholder="Text des Zitats…"></textarea>
    <label for="author">Autor:in (optional)</label>
    <input id="author" name="author" maxlength="120" placeholder="z. B. Mark Twain">
    <div class="row">
      <button type="submit">Speichern</button>
      <a class="button" href="{{ url_for('index') }}">Abbrechen</a>
    </div>
  </form>
{% endif %}
</body></html>
"""

@app.get("/")
def index():
    docs = col.find({}, {"text": 1, "author": 1, "created_at": 1}).sort("created_at", -1)
    quotes = [
        type("Q", (), {
            "_id": d["_id"],
            "text": d.get("text", ""),
            "author": d.get("author", ""),
            "created_at": d.get("created_at") or datetime.utcnow()
        })
        for d in docs
    ]
    return render_template_string(TEMPLATE, view="list", quotes=quotes)

@app.get("/healthz")
def healthz():
    return ("", 204)

@app.get("/q/<string:oid>")
def detail(oid: str):
    try:
        _id = ObjectId(oid)
    except Exception:
        abort(404)
    d = col.find_one({"_id": _id})
    if not d:
        abort(404)
    quote = type("Q", (), {
        "_id": d["_id"],
        "text": d.get("text", ""),
        "author": d.get("author", ""),
        "created_at": d.get("created_at") or datetime.utcnow()
    })
    return render_template_string(TEMPLATE, view="detail", quote=quote, oid=str(_id))

@app.route("/add", methods=["GET", "POST"])
def add():
    if request.method == "POST":
        text = (request.form.get("text") or "").strip()
        author = (request.form.get("author") or "").strip()
        if not text:
            return "Text ist erforderlich.", 400
        res = col.insert_one({"text": text, "author": author, "created_at": datetime.utcnow()})
        return redirect(url_for("detail", oid=str(res.inserted_id)))
    return render_template_string(TEMPLATE, view="add")

@app.post("/del/<string:oid>")
def delete(oid: str):
    try:
        _id = ObjectId(oid)
    except Exception:
        abort(400)
    col.delete_one({"_id": _id})
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)

