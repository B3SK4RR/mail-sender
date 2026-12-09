"""Recipient loading and SMTP delivery for Mail Sender."""

from __future__ import annotations

import csv
import mimetypes
import re
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Callable, Iterable


EMAIL_PATTERN = re.compile(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+\Z")
AUTO_COLUMNS = {"email", "e-mail", "email address", "mail", "mail address"}
SECURITY_MODES = {"SSL", "STARTTLS", "None"}


@dataclass(frozen=True)
class SMTPSettings:
    host: str
    port: int
    security: str
    sender: str
    username: str = ""
    password: str = ""


@dataclass(frozen=True)
class Recipient:
    email: str
    text: str = ""


def gmail_settings(address: str, app_password: str) -> SMTPSettings:
    """Use Gmail's encrypted SMTP endpoint without manual server settings."""
    sender = validate_email(address)
    password = app_password.replace(" ", "").strip()
    if not password:
        raise ValueError("Enter a Gmail app password")
    return SMTPSettings("smtp.gmail.com", 465, "SSL", sender, sender, password)


def validate_email(value: str) -> str:
    address = value.strip()
    if not EMAIL_PATTERN.fullmatch(address):
        raise ValueError(f"Invalid email address: {address!r}")
    return address


def parse_addresses(text: str) -> list[str]:
    return [validate_email(part) for part in re.split(r"[,;\s]+", text) if part]


def _column_index(headers: Iterable[object], requested: str = "", kind: str = "Email") -> int:
    names = [str(header or "").strip() for header in headers]
    key = requested.strip().casefold()
    if key:
        for index, name in enumerate(names):
            if name.casefold() == key:
                return index
        raise ValueError(f"{kind} column {requested!r} was not found")
    for index, name in enumerate(names):
        if name.casefold() in AUTO_COLUMNS:
            return index
    raise ValueError("No email column found; enter its exact header name")


def load_recipient_file(
    path: Path, column: str = "", text_column: str = ""
) -> list[Recipient]:
    path = Path(path)
    if path.suffix.casefold() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = csv.reader(handle)
            headers = next(rows, None)
            if not headers:
                raise ValueError("The CSV file has no header row")
            index = _column_index(headers, column)
            text_index = _column_index(headers, text_column, "Recipient text") if text_column.strip() else None
            return _recipients_from_rows(rows, index, text_index, 2)
    if path.suffix.casefold() == ".xlsx":
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise RuntimeError("Install openpyxl to read .xlsx files") from exc
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            rows = workbook.active.iter_rows(values_only=True)
            headers = next(rows, None)
            if not headers:
                raise ValueError("The spreadsheet has no header row")
            index = _column_index(headers, column)
            text_index = _column_index(headers, text_column, "Recipient text") if text_column.strip() else None
            return _recipients_from_rows(rows, index, text_index, 2)
        finally:
            workbook.close()
    raise ValueError("Recipient file must be .csv or .xlsx")


def _recipients_from_rows(
    rows: Iterable[Iterable[object]], index: int, text_index: int | None, first_row: int
) -> list[Recipient]:
    recipients = []
    for row_number, row in enumerate(rows, start=first_row):
        cells = list(row)
        raw = cells[index] if index < len(cells) else None
        if raw is None or not str(raw).strip():
            continue
        try:
            address = validate_email(str(raw))
        except ValueError as exc:
            raise ValueError(f"Invalid address in row {row_number}") from exc
        text = ""
        if text_index is not None and text_index < len(cells):
            text = str(cells[text_index] or "").strip()
        recipients.append(Recipient(address, text))
    return recipients


def collect_recipients(
    manual: str,
    file_path: Path | None = None,
    column: str = "",
    text_column: str = "",
) -> list[Recipient]:
    recipients = []
    if file_path:
        recipients.extend(load_recipient_file(file_path, column, text_column))
    recipients.extend(Recipient(address) for address in parse_addresses(manual))
    unique = []
    seen = set()
    for recipient in recipients:
        key = recipient.email.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(recipient)
    if not unique:
        raise ValueError("Add at least one recipient")
    return unique


def validate_settings(settings: SMTPSettings) -> None:
    if not settings.host.strip() or any(char.isspace() for char in settings.host):
        raise ValueError("Enter an SMTP host without spaces")
    if not 1 <= settings.port <= 65535:
        raise ValueError("SMTP port must be between 1 and 65535")
    if settings.security not in SECURITY_MODES:
        raise ValueError("Choose SSL, STARTTLS, or None")
    validate_email(settings.sender)
    if bool(settings.username) != bool(settings.password):
        raise ValueError("Enter both username and password, or neither")
    if settings.security == "None" and settings.username:
        raise ValueError("Authentication requires SSL or STARTTLS")


def build_message(
    settings: SMTPSettings,
    recipient: Recipient,
    subject: str,
    body: str,
    attachments: Iterable[Path],
) -> EmailMessage:
    message = EmailMessage()
    message["From"] = validate_email(settings.sender)
    message["To"] = validate_email(recipient.email)
    message["Subject"] = subject
    message.set_content(body.replace("{recipient_text}", recipient.text))
    for path in attachments:
        path = Path(path)
        guessed, _ = mimetypes.guess_type(path.name)
        main_type, sub_type = (guessed or "application/octet-stream").split("/", 1)
        message.add_attachment(
            path.read_bytes(), maintype=main_type, subtype=sub_type, filename=path.name
        )
    return message


def send_batch(
    settings: SMTPSettings,
    recipients: list[Recipient],
    subject: str,
    body: str,
    attachments: list[Path],
    delay: float = 0,
    progress: Callable[[int, int, bool, str], None] | None = None,
) -> tuple[int, int]:
    validate_settings(settings)
    if not recipients:
        raise ValueError("Add at least one recipient")
    if delay < 0:
        raise ValueError("Delay cannot be negative")
    for recipient in recipients:
        validate_email(recipient.email)
    for path in attachments:
        if not Path(path).is_file():
            raise FileNotFoundError(f"Attachment missing: {Path(path).name}")

    if settings.security == "SSL":
        server = smtplib.SMTP_SSL(
            settings.host, settings.port, timeout=30, context=ssl.create_default_context()
        )
    else:
        server = smtplib.SMTP(settings.host, settings.port, timeout=30)

    sent = failed = 0
    with server:
        if settings.security == "STARTTLS":
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        if settings.username:
            server.login(settings.username, settings.password)
        total = len(recipients)
        for index, recipient in enumerate(recipients, start=1):
            error_type = ""
            try:
                server.send_message(build_message(settings, recipient, subject, body, attachments))
                sent += 1
                success = True
            except (OSError, smtplib.SMTPException) as exc:
                failed += 1
                success = False
                error_type = type(exc).__name__
            if progress:
                progress(index, total, success, error_type)
            if index < total and delay:
                time.sleep(delay)
    return sent, failed
