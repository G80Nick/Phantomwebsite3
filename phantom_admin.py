"""Private Flask blueprint for Phantom 3D Views. No credentials in source."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, date
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from zoneinfo import ZoneInfo
from flask import Blueprint, abort, make_response, redirect, render_template_string, request, send_from_directory, url_for

ROOT = Path(__file__).resolve().parent
STORAGE = ROOT.parent / ".phantom-admin-data"
CONFIG = STORAGE / "config.json"
DB = STORAGE / "admin.sqlite3"
ADMIN_COOKIE = "__Secure-phantom-admin"
LOGIN_COOKIE = "__Secure-phantom-login"
STATUSES = ["New lead", "Quoted", "Booked", "In progress", "Delivered", "Archived"]
SERVICES = ["Real estate", "Automotive", "Drone", "3D virtual tour", "Commercial", "Custom"]
TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")
admin = Blueprint("phantom_admin", __name__, url_prefix="/admin")

def private_config():
    if not STORAGE.is_dir() or STORAGE.is_symlink() or not CONFIG.is_file() or CONFIG.is_symlink():
        abort(503)
    if STORAGE.stat().st_mode & 0o077 or CONFIG.stat().st_mode & 0o077:
        abort(503)
    try:
        conf = json.loads(CONFIG.read_text())
        if conf["iterations"] != 600_000 or len(bytes.fromhex(conf["salt"])) != 32 or len(bytes.fromhex(conf["password_hash"])) != 32:
            abort(503)
        if not isinstance(conf["username"], str) or not conf["username"]:
            abort(503)
        return conf
    except (OSError, ValueError, TypeError, KeyError):
        abort(503)

@contextmanager
def database():
    if DB.is_symlink():
        abort(503)
    try:
        if not DB.exists():
            try:
                fd = os.open(DB, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        if DB.stat().st_mode & 0o077:
            abort(503)
        con = sqlite3.connect(DB, timeout=8)
        con.row_factory = sqlite3.Row
    except (OSError, sqlite3.Error):
        abort(503)
    try:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, csrf TEXT NOT NULL, created INTEGER NOT NULL, seen INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts(at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, service TEXT NOT NULL,
            status TEXT NOT NULL, shoot_date TEXT NOT NULL, quoted INTEGER NOT NULL, paid INTEGER NOT NULL, details TEXT NOT NULL,
            updated INTEGER NOT NULL);
        """)
        yield con
        con.commit()
    except sqlite3.Error:
        con.rollback()
        abort(503)
    finally:
        con.close()

def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def valid_token(value):
    return isinstance(value, str) and bool(TOKEN.fullmatch(value))

def auth_session(con):
    token = request.cookies.get(ADMIN_COOKIE, "")
    if not valid_token(token):
        return None
    now = int(time.time())
    row = con.execute("SELECT * FROM sessions WHERE token=?", (token_digest(token),)).fetchone()
    if not row or now-row["created"] > 43200 or now-row["seen"] > 1800:
        if row:
            con.execute("DELETE FROM sessions WHERE token=?", (row["token"],))
        return None
    con.execute("UPDATE sessions SET seen=? WHERE token=?", (now, row["token"]))
    return row

def secure_cookie(response, name, value, seconds=None):
    response.set_cookie(name, value, max_age=seconds, secure=True, httponly=True, samesite="Strict", path="/admin/")
    return response

@admin.before_request
def require_secure():
    # Fail closed on insecure requests; do not trust user-supplied forwarded headers.
    if not request.is_secure:
        abort(403)
    if request.content_length is not None and request.content_length > 24000:
        abort(413)
    private_config()

@admin.after_request
def headers(response):
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response

@admin.route("/assets/admin.css")
def css():
    return send_from_directory(ROOT, "phantom_admin.css", mimetype="text/css")

@admin.route("/login", methods=["GET", "POST"])
def login():
    conf = private_config()
    error = ""
    if request.method == "POST":
        csrf = request.form.get("csrf", "")
        cookie = request.cookies.get(LOGIN_COOKIE, "")
        if not valid_token(csrf) or not valid_token(cookie) or not hmac.compare_digest(csrf, cookie):
            abort(403)
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        now = int(time.time())
        with database() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM attempts WHERE at<?", (now-900,))
            if con.execute("SELECT count(*) FROM attempts").fetchone()[0] >= 8:
                error = "Too many unsuccessful attempts. Try again in 15 minutes."
            else:
                con.execute("INSERT INTO attempts(at) VALUES(?)", (now,))
                if len(password) <= 256 and len(username) <= 100:
                    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(conf["salt"]), conf["iterations"]).hex()
                    matched = hmac.compare_digest(digest, conf["password_hash"]) and hmac.compare_digest(username.encode(), conf["username"].encode())
                else:
                    matched = False
                if matched:
                    token = secrets.token_urlsafe(32)
                    con.execute("DELETE FROM attempts")
                    con.execute("DELETE FROM sessions WHERE created<? OR seen<?", (now-43200,now-1800))
                    old = request.cookies.get(ADMIN_COOKIE,"")
                    if valid_token(old):
                        con.execute("DELETE FROM sessions WHERE token=?", (token_digest(old),))
                    con.execute("INSERT INTO sessions VALUES(?,?,?,?)", (token_digest(token),secrets.token_urlsafe(32),now,now))
                    response = redirect(url_for(".dashboard"), code=303)
                    response.delete_cookie(LOGIN_COOKIE,path="/admin/",secure=True,httponly=True,samesite="Strict")
                    return secure_cookie(response, ADMIN_COOKIE, token, 43200)
                error = "Incorrect username or password."
    csrf = secrets.token_urlsafe(32)
    response = make_response(render_template_string(LOGIN, csrf=csrf, error=error), 429 if error.startswith("Too many") else 200)
    return secure_cookie(response, LOGIN_COOKIE, csrf, 600)

def small_field(key, limit, required=False):
    value=request.form.get(key,"").strip()
    if len(value)>limit or (required and not value):
        raise ValueError("Check required fields and length limits.")
    return value

def amount(key):
    value=small_field(key,14)
    if not value:
        return 0
    if not re.fullmatch(r"\d{1,8}(?:\.\d{1,2})?",value,flags=re.ASCII):
        raise ValueError("Enter a valid dollar amount with up to two decimal places.")
    dollars,_,cents=value.partition(".")
    return int(dollars)*100+int(cents.ljust(2,"0"))

def money(cents):
    return f"${cents/100:,.2f}"

def verify_csrf(row):
    csrf=request.form.get("csrf","")
    if not valid_token(csrf) or not hmac.compare_digest(csrf,row["csrf"]):
        abort(403)

@admin.route("/logout", methods=["POST"])
def logout():
    with database() as con:
        row=auth_session(con)
        if row is None:
            abort(403)
        verify_csrf(row)
        con.execute("DELETE FROM sessions WHERE token=?", (row["token"],))
    response=redirect(url_for(".login"),code=303)
    response.delete_cookie(ADMIN_COOKIE,path="/admin/",secure=True,httponly=True,samesite="Strict")
    return response

@admin.route("/",methods=["GET","POST"])
def dashboard():
    error=""
    with database() as con:
        session=auth_session(con)
        if session is None:
            if request.method=="POST":
                abort(403)
            return redirect(url_for(".login"))
        if request.method=="POST":
            verify_csrf(session)
            try:
                project_id=small_field("id",32)
                name=small_field("name",120,True)
                email=small_field("email",254)
                if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
                    raise ValueError("Enter a valid email address.")
                service=small_field("service",50,True)
                status=small_field("status",50,True)
                shoot=small_field("shoot_date",10)
                if status not in STATUSES or service not in SERVICES:
                    raise ValueError("Select a valid service and status.")
                if shoot and date.fromisoformat(shoot).isoformat()!=shoot:
                    raise ValueError("Enter a valid shoot date.")
                values=(name,email,service,status,shoot,amount("quoted"),amount("paid"),small_field("details",5000),int(time.time()))
                if project_id:
                    if con.execute("UPDATE projects SET name=?,email=?,service=?,status=?,shoot_date=?,quoted=?,paid=?,details=?,updated=? WHERE id=?",(*values,project_id)).rowcount!=1:
                        raise ValueError("Project not found.")
                else:
                    con.execute("INSERT INTO projects VALUES(?,?,?,?,?,?,?,?,?,?)",(secrets.token_hex(16),*values))
                return redirect(url_for(".dashboard"),code=303)
            except ValueError as ex:
                error=str(ex)
        rows=[dict(r) for r in con.execute("SELECT * FROM projects ORDER BY updated DESC")]
        active=[r for r in rows if r["status"]!="Archived"]
        today=datetime.now(ZoneInfo("America/Detroit")).date().isoformat()
        upcoming=sorted((r for r in active if r["status"] in ("Booked","In progress") and r["shoot_date"]>=today),key=lambda r:r["shoot_date"])
        metrics=[("Open leads",sum(r["status"] in ("New lead","Quoted") for r in active),"New inquiries and quotes"),("Upcoming shoots",len(upcoming),"Scheduled and in progress"),("Payments recorded",money(sum(r["paid"] for r in rows)),"Lifetime, manually recorded"),("Outstanding balance",money(sum(max(r["quoted"]-r["paid"],0) for r in active if r["status"] in ("Booked","In progress","Delivered"))),"Booked, active and delivered")]
        filter_status=request.args.get("status","")
        if filter_status not in STATUSES:
            filter_status=""
        visible=[r for r in rows if r["status"]==filter_status] if filter_status else active
        edit=next((r for r in rows if r["id"]==request.args.get("edit","")), None)
        form=edit or dict(id="",name="",email="",service="Real estate",status="New lead",shoot_date="",quoted=0,paid=0,details="")
        if error:
            form={**form,**{k:request.form.get(k,"") for k in ("id","name","email","service","status","shoot_date","details")}}
        return render_template_string(DASHBOARD,csrf=session["csrf"],metrics=metrics,upcoming=upcoming,visible=visible,active=active,services=SERVICES,statuses=STATUSES,selected=filter_status,form=form,edit=edit,error=error,money=money,quoted=request.form.get("quoted","") if error else f'{form["quoted"]/100:.2f}',paid=request.form.get("paid","") if error else f'{form["paid"]/100:.2f}')

LOGIN = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Phantom Views | Private login</title><link rel="stylesheet" href="{{url_for('.css')}}"></head><body class="login-page"><main class="login-card panel"><div class="brand"><img src="/phantom-logo-mark-blue.png" alt="" width="52" height="52"><div><strong>PHANTOM<span>·</span>VIEWS</strong><small>PRIVATE ADMINISTRATION</small></div></div><h1>Welcome back</h1><p>Sign in to manage your photography business.</p>{% if error %}<p class="notice error" role="alert">{{error}}</p>{% endif %}<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Username<input required name="username" autocomplete="username" maxlength="100"></label><label>Password<input required name="password" type="password" autocomplete="current-password" maxlength="256"></label><button>Sign in</button></form><a class="visit" href="/">Return to website</a></main></body></html>"""

DASHBOARD = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Phantom Views | Admin</title><link rel="stylesheet" href="{{url_for('.css')}}"></head><body>
<header class="top"><div class="brand"><img src="/phantom-logo-mark-blue.png" alt="" width="44" height="44"><div><strong>PHANTOM<span>·</span>VIEWS</strong><small>PRIVATE ADMINISTRATION</small></div></div><div class="top-actions"><a class="visit" href="/">View website</a><form method="post" action="{{url_for('.logout')}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="visit secondary">Sign out</button></form></div></header>
<main><div class="intro"><div><p class="eyebrow">PHANTOM 3D VIEWS</p><h1>Business overview</h1><p>Manage inquiries, shoots and project payments.</p></div><div class="private">● Private access</div></div>{% if error %}<p class="notice error" role="alert">{{error}}</p>{% endif %}
<section class="metrics" aria-label="Business totals">{% for label,value,caption in metrics %}<div class="metric"><small>{{label}}</small><strong>{{value}}</strong><span>{{caption}}</span></div>{% endfor %}</section>
<div class="layout"><section class="panel schedule"><div class="panel-head"><div><h2>Upcoming shoots</h2><p>Bookings from today onward.</p></div><span class="count">{{upcoming|length}}</span></div>{% if upcoming %}<div class="agenda">{% for r in upcoming[:8] %}<a class="appointment" href="?edit={{r.id}}#project-form"><div class="date">{{r.shoot_date}}</div><div><strong>{{r.name}}</strong><small>{{r.service}}</small></div><span class="state">{{r.status}}</span></a>{% endfor %}</div>{% else %}<div class="empty"><strong>No upcoming shoots</strong><p>Set a date on a booked project to populate your schedule.</p></div>{% endif %}</section>
<section class="panel form-panel" id="project-form"><div class="panel-head"><div><h2>{{'Edit project' if edit else 'Add project'}}</h2><p>Record a new lead or existing booking.</p></div>{% if edit %}<a href="./#project-form">New</a>{% endif %}</div><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="id" value="{{form.id}}"><label>Client / project name<input name="name" required maxlength="120" value="{{form.name}}" placeholder="Client or property name"></label><label>Email (optional)<input type="email" name="email" maxlength="254" value="{{form.email}}"></label><div class="field-row"><label>Service<select name="service">{% for s in services %}<option{% if form.service==s %} selected{% endif %}>{{s}}</option>{% endfor %}</select></label><label>Status<select name="status">{% for s in statuses %}<option{% if form.status==s %} selected{% endif %}>{{s}}</option>{% endfor %}</select></label></div><label>Shoot date<input name="shoot_date" type="date" value="{{form.shoot_date}}"></label><div class="field-row"><label>Quoted total ($)<input name="quoted" inputmode="decimal" value="{{quoted}}"></label><label>Payments received ($)<input name="paid" inputmode="decimal" value="{{paid}}"></label></div><label>Notes<textarea name="details" maxlength="5000" rows="4" placeholder="Shoot details, locations, deliverables…">{{form.details}}</textarea></label><button>{{'Save changes' if edit else 'Add project'}}</button></form></section>
<section class="panel projects"><div class="panel-head"><div><h2>Projects &amp; leads</h2><p>{{visible|length}} displayed · {{active|length}} active</p></div></div><nav class="filters" aria-label="Project status"><a class="{{'selected' if not selected else ''}}" href="./">All active</a>{% for s in statuses %}<a class="{{'selected' if selected==s else ''}}" href="{{url_for('.dashboard',status=s)}}">{{s}}</a>{% endfor %}</nav>{% if visible %}<div class="table-wrap"><table><thead><tr><th>Client / project</th><th>Service</th><th>Status</th><th>Shoot date</th><th>Quoted</th><th>Paid</th><th></th></tr></thead><tbody>{% for r in visible %}<tr><td><strong>{{r.name}}</strong><small>{{r.email}}</small></td><td>{{r.service}}</td><td><span class="state">{{r.status}}</span></td><td>{{r.shoot_date or '—'}}</td><td>{{money(r.quoted)}}</td><td>{{money(r.paid)}}</td><td><a href="?edit={{r.id}}#project-form">Edit</a></td></tr>{% endfor %}</tbody></table></div>{% else %}<div class="empty"><strong>No projects in this view</strong><p>Add your first project using the form.</p></div>{% endif %}</section></div>
<footer>PHANTOM 3D VIEWS · Private business dashboard · Payment amounts are manually recorded, not linked to Stripe.</footer></main></body></html>"""
