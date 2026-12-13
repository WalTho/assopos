"""Envoi du ticket électronique par e-mail."""
import smtplib
from email.message import EmailMessage


def send_ticket_email(settings, to_email, subject, body_text, pdf_path, pdf_filename):
    host = settings.get("smtp_host", "")
    port = int(settings.get("smtp_port") or 587)
    user = settings.get("smtp_user", "")
    password = settings.get("smtp_password", "")
    use_tls = settings.get("smtp_use_tls", "1") == "1"
    from_addr = settings.get("smtp_from") or user
    from_name = settings.get("smtp_from_name") or settings.get("asso_name", "")

    if not host or not from_addr:
        raise ValueError("Configuration SMTP incomplète. Renseignez-la dans Paramètres.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{from_name} <{from_addr}>" if from_name else from_addr
    msg["To"] = to_email
    msg.set_content(body_text)

    with open(pdf_path, "rb") as f:
        msg.add_attachment(
            f.read(), maintype="application", subtype="pdf", filename=pdf_filename
        )

    with smtplib.SMTP(host, port, timeout=20) as server:
        if use_tls:
            server.starttls()
        if user:
            server.login(user, password)
        server.send_message(msg)
