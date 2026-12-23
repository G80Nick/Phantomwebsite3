import os
import re
import ssl
import smtplib
from email.message import EmailMessage

from flask import Flask, jsonify, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 24 * 1024


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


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


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
