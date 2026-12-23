from __future__ import annotations

import os
import re
import ssl
import smtplib
from email.message import EmailMessage
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 24 * 1024
ROOT = Path(__file__).resolve().parent


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "phantom-contact"})


@app.get("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.post("/api/contact")
def contact():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "Invalid request."}), 400

    values = [payload.get(k) for k in ("name", "email", "details")]
    if any(not isinstance(v, str) for v in values):
        return jsonify({"ok": False, "message": "Please complete all fields before sending."}), 400
    name, email, details = (v.strip() for v in values)
    if (not name or not email or not details or len(name) > 120
            or len(email) > 254 or len(details) > 5000
            or any(c in name + email for c in "\r\n")
            or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
        return jsonify({"ok": False, "message": "Please provide valid contact details."}), 400

    recipient = os.environ.get("CONTACT_TO", "phantom3dviews@gmail.com")
    subject = f"New inquiry from {name}"
    body = f"Name: {name}\nEmail: {email}\n\nDetails:\n{details}"

    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    smtp_use_tls = os.environ.get("SMTP_USE_TLS", "true").lower() == "true"

    if not smtp_user or not smtp_password:
        return jsonify({
            "ok": False,
            "message": "Email delivery is not configured on the server."
        }), 503

    if not smtp_use_tls:
        return jsonify({"ok": False, "message": "Secure email delivery is not configured."}), 503

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = recipient
    msg["Reply-To"] = email
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            if smtp_use_tls:
                server.starttls(context=ssl.create_default_context())
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        return jsonify({"ok": True, "message": "Message sent successfully."})
    except Exception:
        app.logger.exception("Failed to send contact email")
        return jsonify({"ok": False, "message": "The message could not be delivered. Please try again."}), 500


@app.route("/<path:path>")
def serve_static(path: str):
    # Serve only public root-level image assets; never source or configuration.
    if "/" in path or "\\" in path or path.startswith(".") or Path(path).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".ico", ".avif"}:
        abort(404)
    return send_from_directory(ROOT, path)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
