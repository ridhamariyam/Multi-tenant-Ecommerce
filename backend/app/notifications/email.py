"""Queue emails in the outbox and send them through Resend (HTTPS) or SMTP.

Callers only ever `enqueue()` (inside their own transaction), so a mail
provider outage can never fail the API request that caused the email. The
scheduler's `emails` job delivers due emails over one SMTP connection per
batch:

- provider-wide failures (cannot connect, timeout, TLS or login refused,
  sending quota reached) leave every email PENDING with its attempts
  unchanged and raise `EmailProviderError`, so the job shows as failed in the
  System tab and the alert webhook fires;
- a permanent rejection of one message (5xx: bad recipient, rejected
  content) marks that email FAILED at once;
- any other per-message failure (4xx, dropped connection) is retried with
  backoff, and after EMAIL_MAX_ATTEMPTS the email is marked FAILED.

Logs carry the outbox id, kind, tenant and SMTP code, never the recipient,
the body (reset links) or credentials.
"""

from __future__ import annotations

import asyncio
import html
import logging
import smtplib
import ssl
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.notifications.models import EmailStatus, OutboxEmail

logger = logging.getLogger(__name__)


def provider() -> str | None:
    """"resend" when RESEND_API_KEY is set, else "smtp" when SMTP_HOST is, else None (emails wait)."""
    settings = get_settings()
    if settings.resend_api_key:
        return "resend"
    return "smtp" if settings.smtp_host else None


def is_configured() -> bool:
    return provider() is not None


# Emails from Ecommee to a brand's owner or team (never to shoppers).
CLIENT_KINDS = frozenset({
    "account-created", "merchant-password-reset", "merchant-invite", "application-live", "application-changes",
    "payment-received", "pack-receipt", "trial-ending", "renewal-due", "payment-overdue",
    "new-order", "monthly-summary", "order-limit", "order-limit-80", "usage-products-80", "usage-products-100",
    "quota-80", "quota-100", "smtp-check", "plan-cancelled", "plan-cancelled-team",
    "site-enquiry",  # ecommee.online enquiry form, to the Ecommee team itself
    "payment-missed-team",  # a store that never pauses by itself has not paid, to the team
    "billing-alert-team",  # money received that could not be matched, or paid twice, to the team
    "ready-for-review",  # the team moved the store to Review: sign-in link and first payment
    "salesperson-invite",  # a salesperson's dashboard login
    "domain-expiry",  # the owner's own domain runs out: they renew it themselves
    "whatsapp-balance", "daily-summary",  # Pro: messages running out; the owner's day in numbers
    "partner-invite",  # a partner the team added: set-password link
})  # fmt: skip


def clients_only() -> bool:
    return get_settings().email_audience == "clients"


def allowed(kind: str) -> bool:
    """Whether this kind of email is queued and sent at all (EMAIL_AUDIENCE)."""
    return not clients_only() or kind in CLIENT_KINDS or (kind == ORDER_KIND and _order_emails_on())


ORDER_KIND = "order-confirmation"  # queued only for stores whose plan has order emails (Pro)
ORDER_MAX_AGE = timedelta(days=3)  # held back longer than this: too late to be useful to the shopper


def _order_emails_on() -> bool:
    from app.core.flags import PlatformFlag, enabled

    return enabled(PlatformFlag.SHOPPER_ORDER_EMAILS)


async def enqueue(
    session: AsyncSession,
    *,
    kind: str,
    dedupe_key: str,
    to: str,
    subject: str,
    text: str,
    html_body: str | None = None,
    tenant_id: uuid.UUID | None = None,
    from_name: str | None = None,
    reply_to: str | None = None,
) -> bool:
    """Add one email unless an email with this dedupe key exists. Caller commits.

    Returns False without queueing when EMAIL_AUDIENCE keeps this kind back.
    """
    if not allowed(kind):
        return False
    settings = get_settings()
    result = await session.execute(
        insert(OutboxEmail)
        .values(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            kind=kind,
            dedupe_key=dedupe_key[:200],
            to_address=to.strip(),
            from_name=(from_name or settings.email_from_name)[:150],
            reply_to=reply_to,
            subject=subject[:255],
            text_body=text,
            html_body=html_body,
            status=EmailStatus.PENDING,
            attempts=0,
            send_after=datetime.now(timezone.utc),
        )
        .on_conflict_do_nothing(constraint="uq_email_outbox_dedupe_key")
    )
    return bool(result.rowcount)


def simple_html(
    title: str,
    paragraphs: list[str],
    button: tuple[str, str] | None = None,
    logo: tuple[str, str] | None = None,
) -> str:
    """A plain, mail-client-safe layout. Text is escaped; links are attributes.

    `logo` is (https url, alt): the store's logo above the title (only an absolute https
    picture, since mail clients cannot fetch anything else).
    """
    head = ""
    if logo and logo[0].startswith("https://"):
        url, alt = logo
        head = (
            f'<p style="margin:0 0 20px"><img src="{html.escape(url, quote=True)}" '
            f'alt="{html.escape(alt, quote=True)}" style="max-height:48px;max-width:220px;border:0"></p>'
        )
    body = "".join(f'<p style="margin:0 0 14px">{html.escape(p)}</p>' for p in paragraphs)
    if button:
        label, url = button
        body += (
            f'<p style="margin:22px 0"><a href="{html.escape(url, quote=True)}" '
            'style="background:#111;color:#fff;padding:12px 20px;border-radius:6px;'
            f'text-decoration:none;display:inline-block">{html.escape(label)}</a></p>'
        )
    return (
        '<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;'
        'color:#222;background:#f6f6f6;margin:0;padding:24px">'
        '<div style="max-width:560px;margin:0 auto;background:#fff;padding:28px;border-radius:8px">'
        f'{head}<h1 style="font-size:20px;margin:0 0 18px">{html.escape(title)}</h1>{body}</div></body></html>'
    )


def ecommee_html(title: str, paragraphs: list[str], button: tuple[str, str] | None = None) -> str:
    """Emails from Ecommee to its clients: navy header with the Ecommee logo, gold rule, white card.

    Built from tables and inline styles only, which every mail client (Gmail, Outlook,
    Apple Mail) draws the same. Text is escaped; links are attributes. Store emails to
    shoppers keep `simple_html` with the store's own logo.
    """
    from app.subscriptions.constants import SUPPORT_WHATSAPP

    settings = get_settings()
    root = settings.platform_root_domain.strip(".") or "ecommee.online"
    site = f"https://{root}" if root not in {"localhost", "127.0.0.1"} else "https://ecommee.online"
    logo = f"{site}/ecommee/brand/email-logo.png"
    navy, ink, gold, mist, text_colour = "#001462", "#000c4e", "#c9a043", "#f3f5fb", "#1d2547"
    font = "Arial,Helvetica,sans-serif"
    body = "".join(
        f'<p style="margin:0 0 14px;font-size:15px;line-height:1.6;color:{text_colour}">{html.escape(p)}</p>'
        for p in paragraphs
    )
    if button:
        label, url = button
        body += (
            '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 8px"><tr>'
            f'<td style="background:{navy};border-radius:10px">'
            f'<a href="{html.escape(url, quote=True)}" style="display:inline-block;padding:14px 26px;font-family:{font};'
            f'font-size:15px;font-weight:bold;color:#ffffff;text-decoration:none;border-radius:10px">{html.escape(label)}</a>'
            "</td></tr></table>"
        )
    wa = f"https://wa.me/{SUPPORT_WHATSAPP}"
    return (
        '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>{html.escape(title)}</title></head>"
        f'<body style="margin:0;padding:0;background:{mist}">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{mist}"><tr>'
        '<td align="center" style="padding:24px 12px">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px">'
        # Header: logo on navy, then a thin gold rule.
        f'<tr><td style="background:{ink};border-radius:16px 16px 0 0;padding:22px 28px">'
        f'<a href="{site}" style="text-decoration:none"><img src="{logo}" alt="Ecommee" width="156" height="32" '
        'style="display:block;border:0;height:32px;width:156px"></a></td></tr>'
        f'<tr><td style="background:{gold};height:4px;line-height:4px;font-size:0">&nbsp;</td></tr>'
        # Card.
        f'<tr><td style="background:#ffffff;padding:30px 28px 24px;font-family:{font}">'
        f'<h1 style="margin:0 0 18px;font-size:22px;line-height:1.3;color:{navy};font-family:{font}">{html.escape(title)}</h1>'
        f"{body}</td></tr>"
        # Footer.
        f'<tr><td style="background:#ffffff;border-top:1px solid #e3e7f3;border-radius:0 0 16px 16px;padding:18px 28px;'
        f'font-family:{font};font-size:13px;line-height:1.6;color:#5a6286">'
        f'Questions? Message us on <a href="{wa}" style="color:{navy};font-weight:bold">WhatsApp</a>.<br>'
        f'<a href="{site}" style="color:#5a6286">Ecommee</a> · your own online store'
        "</td></tr></table></td></tr></table></body></html>"
    )


def _build(email: OutboxEmail) -> EmailMessage:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = formataddr((email.from_name, settings.email_from_address))
    message["To"] = email.to_address
    message["Subject"] = email.subject
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=settings.email_from_address.split("@")[-1])
    reply_to = email.reply_to or (settings.email_reply_to or "").strip()
    if reply_to:
        message["Reply-To"] = reply_to
    # Lets the HTTPS provider drop a repeat of the same outbox email (Idempotency-Key).
    message["X-Ecommee-Outbox-Id"] = str(email.id)
    message.set_content(email.text_body)
    if email.html_body:
        message.add_alternative(email.html_body, subtype="html")
    return message


class EmailProviderError(RuntimeError):
    """The SMTP provider itself is unusable right now; nothing was marked failed."""


class SmtpConnectError(smtplib.SMTPException):
    """Connecting, TLS or login failed (the original error is the __cause__)."""

    def __init__(self, cause: BaseException) -> None:
        super().__init__(f"{type(cause).__name__}: {_detail(cause)}")
        self.cause = cause
        self.smtp_code = _smtp_code(cause)


class SmtpTransport:
    """One authenticated SMTP connection, opened lazily and reused for a batch."""

    def __init__(self) -> None:
        self.client: smtplib.SMTP | None = None
        self.tls: dict[str, str | None] = {}

    def open(self) -> None:
        settings = get_settings()
        context = ssl.create_default_context()  # verifies the certificate and host name
        if settings.smtp_security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds, context=context
            )
        else:
            client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds)
        try:
            client.ehlo()
            if settings.smtp_security == "starttls":
                client.starttls(context=context)  # raises SMTPNotSupportedError if the server cannot
                client.ehlo()
            sock = getattr(client, "sock", None)
            if isinstance(sock, ssl.SSLSocket):
                self.tls = {"version": sock.version(), "cipher": (sock.cipher() or (None,))[0]}
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password or "")
        except BaseException:
            _quietly_close(client)
            raise
        self.client = client

    def send(self, message: EmailMessage) -> None:
        if self.client is None:
            try:
                self.open()
            except (smtplib.SMTPException, OSError) as exc:  # refused, timeout, TLS, login
                raise SmtpConnectError(exc) from exc
        assert self.client is not None
        self.client.send_message(message)

    def reset(self) -> None:
        """Drop a connection that may be broken; the next send reconnects."""
        if self.client is not None:
            _quietly_close(self.client)
            self.client = None

    def close(self) -> None:
        if self.client is not None:
            try:
                self.client.quit()
            except Exception:
                _quietly_close(self.client)
            self.client = None


def _quietly_close(client: smtplib.SMTP) -> None:
    try:
        client.close()
    except Exception:
        pass


class ResendError(Exception):
    """Resend answered with an error (status and Resend's error name kept for classifying)."""

    def __init__(self, status: int, name: str, message: str) -> None:
        super().__init__(f"Resend {status} {name}: {message}"[:400])
        self.status, self.name = status, name


class ResendConnectError(ResendError):
    """Resend could not be reached at all (DNS, connect, TLS, timeout)."""


class ResendTransport:
    """Sends over Resend's HTTPS API; same interface as SmtpTransport.

    Each request carries the outbox id as Idempotency-Key, so a repeat of the
    same email (a retry after a timeout, two senders) is delivered once.
    Requests are spaced to stay under Resend's rate limit.
    """

    def __init__(self, client=None) -> None:
        import httpx

        settings = get_settings()
        self.client = client or httpx.Client(
            base_url=settings.resend_api_url.rstrip("/"),
            timeout=settings.smtp_timeout_seconds,
            headers={"Authorization": f"Bearer {settings.resend_api_key}", "User-Agent": "ecommee-outbox/1"},
        )
        self.interval = settings.resend_min_interval_seconds
        self.last = 0.0
        self.last_id = ""
        self.tls: dict[str, str | None] = {"version": "HTTPS", "cipher": None}

    @staticmethod
    def payload(message: EmailMessage) -> tuple[dict[str, object], str | None]:
        body: dict[str, object] = {"from": str(message["From"]), "to": [str(message["To"])], "subject": str(message["Subject"])}
        if message["Reply-To"]:
            body["reply_to"] = str(message["Reply-To"])
        for part in message.walk():
            if part.is_multipart():
                continue
            kind = part.get_content_type()
            if kind == "text/plain" and "text" not in body:
                body["text"] = part.get_content()
            elif kind == "text/html" and "html" not in body:
                body["html"] = part.get_content()
        return body, message["X-Ecommee-Outbox-Id"]

    def send(self, message: EmailMessage) -> None:
        import time

        import httpx

        wait = self.last + self.interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        body, key = self.payload(message)
        headers = {"Idempotency-Key": f"outbox-{key}"} if key else {}
        try:
            response = self.client.post("/emails", json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise ResendConnectError(0, type(exc).__name__, str(exc)[:200]) from exc
        finally:
            self.last = time.monotonic()
        if response.status_code < 300:
            try:
                self.last_id = str(response.json().get("id") or "")
            except ValueError:
                self.last_id = ""
            return
        try:
            data = response.json()
        except ValueError:
            data = {}
        raise ResendError(response.status_code, str(data.get("name") or "error"), str(data.get("message") or response.text)[:200])

    def reset(self) -> None:
        pass  # each request stands alone

    def close(self) -> None:
        self.client.close()


def _default_transport():
    return ResendTransport() if provider() == "resend" else SmtpTransport()


# Swappable in tests (a fake transport, or a fake smtplib.SMTP underneath).
open_transport = _default_transport


def _smtp_code(exc: BaseException) -> int | None:
    if isinstance(exc, ResendError):
        return exc.status or None
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codes = [code for code, _ in exc.recipients.values()]
        return max(codes) if codes else None
    code = getattr(exc, "smtp_code", None)
    return code if isinstance(code, int) else None


def _detail(exc: BaseException) -> str:
    error = getattr(exc, "smtp_error", None)
    if isinstance(error, bytes):
        return error.decode("utf-8", "replace")
    return str(exc)


def classify(exc: BaseException) -> str:
    """'provider' (stop the batch, keep emails), 'permanent' (this email failed) or 'retry'."""
    if isinstance(exc, ResendError):
        if isinstance(exc, ResendConnectError) or exc.status in (401, 403, 429) or exc.status >= 500:
            return "provider"  # key, unverified domain, rate limit or daily quota, outage: all emails wait
        if exc.status == 409:
            return "retry"  # the same email is being sent right now (idempotency): look again later
        return "permanent"  # 400/422: this message (recipient, content) is refused
    code = _smtp_code(exc)
    detail = _detail(exc)
    if isinstance(exc, (smtplib.SMTPAuthenticationError, smtplib.SMTPNotSupportedError, smtplib.SMTPHeloError)):
        return "provider"
    if isinstance(exc, (SmtpConnectError, smtplib.SMTPConnectError)):
        return "provider"
    # Gmail answers 550 5.4.5 / 421 4.7.0 when the account's daily quota or rate is exceeded.
    if "5.4.5" in detail or "4.7.0" in detail or code == 421:
        return "provider"
    if isinstance(exc, (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError)):
        return "permanent" if code is not None and 500 <= code < 600 else "retry"
    return "retry"  # disconnects, timeouts mid-send, 4xx, malformed message (ValueError)


def _error_name(exc: BaseException) -> str:
    return type(exc.cause).__name__ if isinstance(exc, SmtpConnectError) else type(exc).__name__


def _backoff(attempts: int) -> timedelta:
    return timedelta(minutes=min(2 ** attempts, 240))


def _log(level: int, event: str, email: OutboxEmail | None = None, **fields: object) -> None:
    extra = {"event": event, **fields}
    if email is not None:
        extra.update(email_id=str(email.id), kind=email.kind, tenant_id=str(email.tenant_id) if email.tenant_id else None, attempts=email.attempts)
    logger.log(level, event, extra=extra)


# Emails that carry a link which stops working: never sent once it has (e.g. after a provider outage).
# Matches app/notifications/password_reset.py and app/auth/email_password.py.
LINK_LIFETIMES = {
    "merchant-password-reset": timedelta(hours=1),
    "customer-password-reset": timedelta(hours=1),
    "merchant-invite": timedelta(days=7),
}


async def skip_expired(session: AsyncSession, now: datetime | None = None) -> int:
    """Mark queued emails whose link has expired SKIPPED (the person asks again). Caller commits."""
    from sqlalchemy import update

    now = now or datetime.now(timezone.utc)
    skipped = 0
    for kind, lifetime in LINK_LIFETIMES.items():
        result = await session.execute(
            update(OutboxEmail)
            .where(OutboxEmail.status == EmailStatus.PENDING, OutboxEmail.kind == kind, OutboxEmail.created_at < now - lifetime)
            .values(status=EmailStatus.SKIPPED, last_error="skipped: its link expired before it could be sent")
        )
        skipped += result.rowcount or 0
    if skipped:
        _log(logging.WARNING, "email.skipped_expired", count=skipped)
    return skipped


async def send_due(session: AsyncSession, *, limit: int = 50) -> dict[str, int]:
    """Deliver due emails. Rows are locked (SKIP LOCKED) so two senders never double-send."""
    if not is_configured():
        return {"sent": 0, "failed": 0, "skipped_unconfigured": 1}
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expired = await skip_expired(session, now)
    due = [OutboxEmail.status == EmailStatus.PENDING, OutboxEmail.send_after <= now]
    if clients_only():  # shopper emails queued earlier stay PENDING, unsent
        sendable = OutboxEmail.kind.in_(CLIENT_KINDS)
        if _order_emails_on():
            sendable = or_(sendable, and_(OutboxEmail.kind == ORDER_KIND, OutboxEmail.created_at > now - ORDER_MAX_AGE))
        due.append(sendable)
    rows = (
        await session.scalars(
            select(OutboxEmail)
            .where(*due)
            .order_by(OutboxEmail.send_after)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()
    if not rows:
        if expired:
            await session.commit()
            return {"sent": 0, "failed": 0, "skipped_expired": expired}
        return {"sent": 0, "failed": 0}
    transport = open_transport()
    sent = failed = retrying = 0
    provider_error: BaseException | None = None
    try:
        for email in rows:
            try:
                await asyncio.to_thread(transport.send, _build(email))
            except (smtplib.SMTPException, OSError, ValueError, ResendError) as exc:
                kind = classify(exc)
                if kind == "provider":
                    provider_error = exc
                    _log(logging.ERROR, "email.provider_unavailable", email, error=_error_name(exc), smtp_code=_smtp_code(exc))
                    break  # this email and the rest stay PENDING, attempts unchanged
                email.attempts += 1
                email.last_error = f"{type(exc).__name__}: {_detail(exc)}"[:500]
                if kind == "permanent" or email.attempts >= settings.email_max_attempts:
                    email.status = EmailStatus.FAILED
                    failed += 1
                    _log(logging.WARNING, "email.failed", email, error=type(exc).__name__, smtp_code=_smtp_code(exc))
                else:
                    email.send_after = now + _backoff(email.attempts)
                    retrying += 1
                    _log(logging.WARNING, "email.retry", email, error=type(exc).__name__, smtp_code=_smtp_code(exc))
                await asyncio.to_thread(transport.reset)
                continue
            email.attempts += 1
            email.status = EmailStatus.SENT
            email.sent_at = datetime.now(timezone.utc)
            email.last_error = None
            sent += 1
            _log(logging.INFO, "email.sent", email)
    finally:
        await asyncio.to_thread(transport.close)
        await session.commit()
    if provider_error is not None:
        cause = provider_error.cause if isinstance(provider_error, SmtpConnectError) else provider_error
        code = _smtp_code(provider_error)
        raise EmailProviderError(
            f"{'Resend' if provider() == 'resend' else 'SMTP'} provider unavailable ({_error_name(provider_error)}"
            + (f" {code}" if code else "")
            + f": {_detail(cause)[:200]}); {sent} sent, the rest stay queued"
        ) from provider_error
    result = {"sent": sent, "failed": failed, "retrying": retrying}
    if expired:
        result["skipped_expired"] = expired
    return result
