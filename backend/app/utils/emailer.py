"""Outgoing email (OTP codes and match alerts). Falls back to console logging if SMTP is not set up."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from html import escape

from ..core.config import settings

log = logging.getLogger("sjc.email")


def send_email(to: str, subject: str, html: str, text: str) -> None:
    if not settings.smtp_host:
        log.warning(
            "SMTP is not configured, so this email was NOT sent.\n  To: %s\n  Subject: %s\n%s",
            to, subject, text,
        )
        return

    sender = settings.smtp_from or settings.smtp_user
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.smtp_from_name, sender))
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    try:
        context = ssl.create_default_context()
        if settings.smtp_use_ssl:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=20) as s:
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
                s.ehlo()
                s.starttls(context=context)
                s.ehlo()
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
        log.info("Email sent to %s (%s)", to, subject)
    except Exception:
        log.exception("Failed to send email to %s", to)


# --------------------------------------------------------------------------
# OTP
# --------------------------------------------------------------------------
def send_otp_email(email: str, name: str, code: str, purpose: str) -> None:
    safe_name = escape(name or "there")
    if purpose == "signup":
        subject = "SJC Lost & Found - Verify your email"
        title = "Verify your email"
        intro = "Use this One-Time Password (OTP) to finish creating your account:"
        plain_intro = "Use this code to finish creating your account:"
    else:
        subject = "SJC Lost & Found - Password Reset OTP"
        title = "Password Reset Request"
        intro = "Your One-Time Password (OTP) to reset your account is:"
        plain_intro = "Your code to reset your password is:"

    html = f"""
    <div style="font-family: Arial, sans-serif; padding: 20px; max-width: 600px; margin: 0 auto; border: 1px solid #e5e7eb; border-radius: 10px;">
        <h2 style="color: #166534;">{title}</h2>
        <p>Hi <strong>{safe_name}</strong>,</p>
        <p>{intro}</p>
        <div style="background: #f0fdf4; padding: 15px; text-align: center; border-radius: 8px; margin: 20px 0; border: 1px solid #bbf7d0;">
            <h1 style="margin: 0; color: #166534; letter-spacing: 5px;">{code}</h1>
        </div>
        <p>This code is valid for {settings.otp_ttl_minutes} minutes. If you did not request this, please ignore this email.</p>
    </div>
    """
    text = (
        f"Hi {name or 'there'},\n\n{plain_intro}\n\n    {code}\n\n"
        f"This code is valid for {settings.otp_ttl_minutes} minutes. "
        "If you did not request this, please ignore this email."
    )
    send_email(email, subject, html, text)


# --------------------------------------------------------------------------
# Match alerts (replaces pb_hooks/main.pb.js)
# --------------------------------------------------------------------------
def send_match_emails(payload: dict) -> None:
    """payload: plain dict built before the DB session closed. Each owner gets their own email."""
    link = f"{settings.frontend_url.rstrip('/')}/items.html"
    recipients: dict[str, str] = {}
    for key in ("lost_owner", "found_owner"):
        owner = payload[key]
        recipients.setdefault(owner["email"], owner["name"] or "User")

    for email, name in recipients.items():
        send_email(
            email,
            f"Potential Match Found \u2014 {payload['lost_name']}",
            _match_html(payload, name, link),
            _match_text(payload, name),
        )


def _match_text(p: dict, name: str) -> str:
    return (
        "AI Found a Potential Match!\n\n"
        f"Hi {name},\n\n"
        f"AI found a {p['score']}% match between these reports:\n\n"
        f"LOST: {p['lost_name']} ({p['lost_location']})\n"
        f"FOUND: {p['found_name']} ({p['found_location']})\n\n"
        f"Reason: {p['reason']}\n\n"
        "Visit the SJC Lost & Found website to confirm and chat.\n\n"
        "(c) SJC Campus Lost & Found"
    )


def _match_html(p: dict, name: str, link: str) -> str:
    e = escape
    return f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; background: #f0fdf4;">
        <div style="background: linear-gradient(135deg, #166534, #15803d); color: #fff; padding: 30px; border-radius: 12px 12px 0 0; text-align: center;">
            <h1 style="margin: 0 0 8px 0; font-size: 24px;">AI Found a Potential Match!</h1>
            <p style="margin: 0; opacity: 0.9; font-size: 14px;">SJC Campus Lost &amp; Found</p>
        </div>
        <div style="background: #fff; padding: 30px; border-radius: 0 0 12px 12px;">
            <p style="color: #0a0a0a; font-size: 15px; margin-bottom: 20px;">Hi <strong>{e(name)}</strong>,</p>
            <p style="color: #333; font-size: 14px; line-height: 1.6; margin-bottom: 24px;">
                AI found a potential match between reports with <strong>{e(str(p['score']))}% confidence</strong>.
            </p>
            <div style="background: #f0fdf4; border-left: 4px solid #166534; padding: 16px; border-radius: 8px; margin-bottom: 20px;">
                <h3 style="margin: 0 0 12px 0; color: #166534; font-size: 16px;">Match Details</h3>
                <div style="margin-bottom: 10px;">
                    <p style="margin: 0 0 4px 0; font-size: 12px; color: #666; text-transform: uppercase; font-weight: 700;">LOST ITEM</p>
                    <p style="margin: 0; font-size: 14px; color: #0a0a0a;"><strong>{e(p['lost_name'])}</strong></p>
                    <p style="margin: 2px 0 0 0; font-size: 13px; color: #666;">Location: {e(p['lost_location'])}</p>
                </div>
                <div style="text-align: center; color: #166534; font-size: 20px; margin: 8px 0;">&darr;&uarr;</div>
                <div>
                    <p style="margin: 0 0 4px 0; font-size: 12px; color: #666; text-transform: uppercase; font-weight: 700;">FOUND ITEM</p>
                    <p style="margin: 0; font-size: 14px; color: #0a0a0a;"><strong>{e(p['found_name'])}</strong></p>
                    <p style="margin: 2px 0 0 0; font-size: 13px; color: #666;">Location: {e(p['found_location'])}</p>
                </div>
                <div style="margin-top: 12px; padding-top: 12px; border-top: 1px solid #dcfce7;">
                    <p style="margin: 0; font-size: 12px; color: #666;"><strong>Reason:</strong> {e(p['reason'])}</p>
                </div>
            </div>
            <p style="color: #333; font-size: 14px; line-height: 1.6; margin-bottom: 24px;">
                Visit the <strong>SJC Lost &amp; Found</strong> website to confirm the match and chat with the other user.
            </p>
            <div style="text-align: center; margin: 30px 0;">
                <a href="{e(link)}" style="display: inline-block; background: linear-gradient(135deg, #166534, #15803d); color: #fff; padding: 14px 32px; border-radius: 25px; text-decoration: none; font-weight: 800; font-size: 15px;">View Match &rarr;</a>
            </div>
            <p style="color: #999; font-size: 12px; line-height: 1.5; margin-top: 30px; padding-top: 20px; border-top: 1px solid #e5e7eb;">
                If this is not your item, click <strong>"Not My Item"</strong> on the website to dismiss the match.
            </p>
        </div>
        <p style="text-align: center; color: #999; font-size: 11px; margin-top: 20px;">
            &copy; SJC Campus Lost &amp; Found &mdash; Automated message, please do not reply.
        </p>
    </div>
    """
