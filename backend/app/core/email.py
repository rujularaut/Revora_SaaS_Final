import html
import logging
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from app.core.config import settings

logger = logging.getLogger(__name__)


def is_email_configured() -> bool:
    return bool(
        (settings.SMTP_USER or "").strip() and (settings.SMTP_PASSWORD or "").strip() and settings.email_sender
    )


def send_password_reset_email(
    to_email: str,
    full_name: str,
    reset_url: str,
    token: str,
) -> bool:
    """
    Sends a real password reset email via Gmail SMTP (smtp.gmail.com).
    All credentials and settings are loaded strictly from environment variables via settings.
    """
    # The name is free text typed by whoever signed up with this address, who may not own
    # it: one line, and escaped in HTML, so it cannot add content to our email.
    display_name = " ".join((full_name or "").split())[:80] or "User"
    subject = "Reset your TickReply password"
    safe_name, safe_email = html.escape(display_name), html.escape(to_email)

    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f6f9fc; margin: 0; padding: 24px; }}
        .container {{ max-width: 560px; margin: 0 auto; background: #ffffff; border-radius: 20px; padding: 36px; border: 1px solid #e6ebf1; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.03); }}
        .logo {{ font-size: 22px; font-weight: 800; color: #111827; letter-spacing: -0.5px; margin-bottom: 24px; }}
        .logo span {{ color: #6366f1; }}
        h1 {{ font-size: 22px; color: #111827; margin-top: 0; font-weight: 700; }}
        p {{ font-size: 14px; line-height: 24px; color: #4b5563; }}
        .highlight {{ font-weight: 600; color: #111827; }}
        .btn-container {{ text-align: center; margin: 28px 0; }}
        .btn {{ display: inline-block; background-color: #111827; color: #ffffff !important; padding: 14px 36px; text-decoration: none; border-radius: 9999px; font-size: 14px; font-weight: 600; box-shadow: 0 2px 6px rgba(0,0,0,0.1); }}
        .note {{ font-size: 12px; color: #6b7280; background: #f9fafb; padding: 12px 16px; border-radius: 12px; border: 1px solid #f3f4f6; }}
        .footer {{ font-size: 11px; color: #9ca3af; margin-top: 32px; border-top: 1px solid #f3f4f6; padding-top: 20px; }}
        .code-box {{ background: #f3f4f6; padding: 12px; border-radius: 8px; font-family: monospace; font-size: 12px; word-break: break-all; color: #374151; margin-top: 8px; }}
      </style>
    </head>
    <body>
      <div class="container">
        <div class="logo">TickReply<span>.ai</span></div>
        <h1>Here is your password reset link</h1>
        <p>Hello <span class="highlight">{safe_name}</span>,</p>
        <p>We received a request to reset your password for your TickReply account (<strong>{safe_email}</strong>).</p>
        <p>Please click the button below to choose a new password. For your security, this reset link will expire in <strong>30 minutes</strong>:</p>
        <div class="btn-container">
          <a href="{reset_url}" class="btn" target="_blank">Reset My Password</a>
        </div>
        <div class="note">
          🔒 <strong>Security Tip:</strong> If you did not initiate this request, you can safely ignore this email. No changes will be made to your account.
        </div>
        <div class="footer">
          <p>Having trouble clicking the button? Copy and paste this URL into your browser:</p>
          <div class="code-box">{reset_url}</div>
        </div>
      </div>
    </body>
    </html>
    """

    plain_text = f"""
    TickReply — Password Reset Request
    
    Hello {display_name},
    
    Here is your password reset link for TickReply (associated with {to_email}):
    
    {reset_url}
    
    This link is valid for 30 minutes. If you did not request this, please ignore this email.
    """

    smtp_host = settings.SMTP_HOST or "smtp.gmail.com"
    smtp_port = int(settings.SMTP_PORT or 587)
    smtp_user = (settings.SMTP_USER or "").strip()
    smtp_password = (settings.SMTP_PASSWORD or "").replace(" ", "").strip()
    from_email = settings.email_sender
    from_name = settings.EMAILS_FROM_NAME or "TickReply AI"

    if not is_email_configured():
        logger.error("Password reset email not sent: SMTP or its verified sender address is not configured.")
        return False

    # Without a context Python would not check the server's certificate.
    tls = ssl.create_default_context()
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = formataddr((from_name, from_email))
        msg["To"] = to_email

        msg.attach(MIMEText(plain_text, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15, context=tls) as server:
                server.login(smtp_user, smtp_password)
                server.sendmail(from_email, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=tls)
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.sendmail(from_email, [to_email], msg.as_string())

        logger.info("Password reset email accepted by the SMTP server.")
        return True
    except Exception as e:
        logger.error("Password reset email failed: %s", type(e).__name__)
        return False
