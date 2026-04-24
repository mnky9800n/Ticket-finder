import os
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from dotenv import load_dotenv

load_dotenv()

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", SMTP_USER)


def _fmt_date(date_str: str | None) -> str:
    if not date_str:
        return "Date TBD"
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        return dt.strftime("%a, %b %-d at %-I:%M %p")
    except Exception:
        return date_str


def _build_html(location: str, events: list[dict]) -> str:
    if not events:
        body = f"""
        <p style="color:#555;font-size:1rem;">
          We searched your artists but couldn't find any concerts near <strong>{location}</strong>
          in the next 30 days. Check back next week!
        </p>"""
    else:
        rows = "".join(
            f"""
            <tr>
              <td style="padding:12px 8px;border-bottom:1px solid #eee;font-weight:600;color:#1DB954;">
                {event['artist']}
              </td>
              <td style="padding:12px 8px;border-bottom:1px solid #eee;">{event['name']}</td>
              <td style="padding:12px 8px;border-bottom:1px solid #eee;">
                {event.get('venue_name','TBD')}{', ' + event['venue_city'] if event.get('venue_city') else ''}
              </td>
              <td style="padding:12px 8px;border-bottom:1px solid #eee;">{_fmt_date(event.get('date'))}</td>
              <td style="padding:12px 8px;border-bottom:1px solid #eee;">
                {'<a href="' + event['url'] + '" style="color:#1DB954;font-weight:700;text-decoration:none;">Tickets →</a>' if event.get('url') else ''}
              </td>
            </tr>"""
            for event in events
        )
        body = f"""
        <table style="width:100%;border-collapse:collapse;font-size:0.9rem;">
          <thead>
            <tr style="background:#f8f8f8;color:#333;">
              <th style="padding:12px 8px;text-align:left;">Artist</th>
              <th style="padding:12px 8px;text-align:left;">Show</th>
              <th style="padding:12px 8px;text-align:left;">Venue</th>
              <th style="padding:12px 8px;text-align:left;">Date</th>
              <th style="padding:12px 8px;text-align:left;">Tickets</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>"""

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
             background:#f5f5f5;margin:0;padding:20px;">
  <div style="max-width:680px;margin:0 auto;background:white;border-radius:12px;
              padding:36px;box-shadow:0 2px 12px rgba(0,0,0,.08);">
    <div style="text-align:center;margin-bottom:28px;">
      <h1 style="color:#1DB954;margin:0;font-size:1.8rem;">🎵 Your Weekly Concert Digest</h1>
      <p style="color:#666;margin-top:8px;">
        Upcoming shows near <strong>{location}</strong> from artists you listen to
      </p>
    </div>
    {body}
    <div style="text-align:center;margin-top:32px;padding-top:20px;border-top:1px solid #eee;
                color:#aaa;font-size:0.8rem;">
      You're receiving this weekly digest from Concert Finder because you signed up with this
      email address. Events are sourced from your Spotify listening history via Ticketmaster.
    </div>
  </div>
</body>
</html>"""


def send_concert_email(to_email: str, location: str, events: list[dict]) -> bool:
    if not SMTP_USER or not SMTP_PASSWORD:
        print(f"[email] SMTP not configured — skipping send to {to_email} ({len(events)} events)")
        return False

    count = len(events)
    subject = (
        f"🎵 {count} upcoming concert{'s' if count != 1 else ''} near you this month"
        if count
        else "🎵 Your weekly concert digest"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = EMAIL_FROM
    msg["To"] = to_email
    msg.attach(MIMEText(_build_html(location, events), "html"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as srv:
            srv.ehlo()
            srv.starttls()
            srv.login(SMTP_USER, SMTP_PASSWORD)
            srv.sendmail(EMAIL_FROM, to_email, msg.as_string())
        print(f"[email] Sent to {to_email}")
        return True
    except Exception as exc:
        print(f"[email] Failed sending to {to_email}: {exc}")
        return False
