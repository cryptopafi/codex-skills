#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_COPY_TO = "@callmepafi"
DEFAULT_OWNER_ALIASES = {"@callmepafi", "callmepafi"}
LEONARDO_ACCOUNT_ID = "leonardo-concierge"
LEONARDO_ACCOUNT_DISPLAY = "Leonardo Concierge"
_ENV_LOADED = False
_PROFILE_CONFIG: dict[str, Any] | None = None
DEFAULT_PROFILE_CONFIG: dict[str, Any] = {
    "env_files": ["${TELEGRAM_SEND_ENV_FILE}"],
    "sender_accounts": {
        LEONARDO_ACCOUNT_ID: {
            "display": LEONARDO_ACCOUNT_DISPLAY,
            "session_candidates": [
                "${TELEGRAM_LEONARDO_CONCIERGE_SESSION}",
                "${LEONARDO_CONCIERGE_TELEGRAM_SESSION}",
                "${CONCIERGE_TELEGRAM_SESSION}",
                "${PROFILE_HOME}/data/telegram-user/concierge_telegram.session",
                "${PROFILE_HOME}/data/telegram-user/concierge_telegram",
                "${HERMES_CONCIERGE_PROFILE_HOME}/data/telegram-user/concierge_telegram.session",
                "${HERMES_CONCIERGE_PROFILE_HOME}/data/telegram-user/concierge_telegram",
            ],
        },
        "default": {
            "display": "Default Telegram session",
            "session_candidates": [
                "${TELEGRAM_SESSION_SOURCE}",
                "${TELEGRAM_SESSION_PATH}",
            ],
        },
    },
}


class TelegramSendError(RuntimeError):
    def __init__(self, message: str, payload: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.payload = payload


@dataclass
class Attachment:
    path: Path
    sha256: str
    size: int
    sensitive_hits: list[str]


@dataclass
class PreparedSession:
    path: Path
    owns_parent_dir: bool


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_env_file(path: Path) -> None:
    if not path.exists() or not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = value.strip().strip('"').strip("'")


def merge_profile_config(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = json.loads(json.dumps(base))
    for raw_path in overlay.get("env_files", []):
        if isinstance(raw_path, str) and raw_path not in merged["env_files"]:
            merged["env_files"].append(raw_path)
    accounts = overlay.get("sender_accounts", {})
    if isinstance(accounts, dict):
        for account_id, account_config in accounts.items():
            if not isinstance(account_id, str) or not isinstance(account_config, dict):
                continue
            current = merged["sender_accounts"].setdefault(account_id, {"display": account_id, "session_candidates": []})
            display = account_config.get("display")
            if isinstance(display, str) and display.strip():
                current["display"] = display.strip()
            for raw_path in account_config.get("session_candidates", []):
                if isinstance(raw_path, str) and raw_path not in current["session_candidates"]:
                    current["session_candidates"].append(raw_path)
    return merged


def read_profile_config(path: Path, required: bool = False) -> dict[str, Any] | None:
    if not path.exists() or not path.is_file():
        if required:
            raise TelegramSendError(f"Telegram send profile config not found: {path}")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TelegramSendError(f"Cannot read Telegram send profile config: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise TelegramSendError(f"Telegram send profile config must be a JSON object: {path}")
    return data


def profile_config() -> dict[str, Any]:
    global _PROFILE_CONFIG
    if _PROFILE_CONFIG is not None:
        return _PROFILE_CONFIG
    merged = json.loads(json.dumps(DEFAULT_PROFILE_CONFIG))
    config_paths: list[tuple[Path, bool]] = [(Path(__file__).with_name("profiles.local.json"), False)]
    user_config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")).expanduser() / "telegram-send" / "profiles.json"
    config_paths.append((user_config, False))
    explicit_config = os.environ.get("TELEGRAM_SEND_PROFILE_CONFIG")
    if explicit_config:
        config_paths.append((expand_candidate(explicit_config), True))
    for path, required in config_paths:
        data = read_profile_config(path, required=required)
        if data:
            merged = merge_profile_config(merged, data)
    _PROFILE_CONFIG = merged
    return merged


def unresolved_env_reference(value: str) -> bool:
    return re.search(r"\$(\{[^}]+\}|[A-Za-z_][A-Za-z0-9_]*)", value) is not None


def expand_profile_path(value: str) -> Path | None:
    expanded = os.path.expandvars(value)
    if not expanded.strip():
        return None
    if unresolved_env_reference(expanded):
        return None
    return Path(expanded).expanduser()


def load_runtime_env() -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    for raw_candidate in profile_config().get("env_files", []):
        if not isinstance(raw_candidate, str):
            continue
        candidate = expand_profile_path(raw_candidate)
        if candidate:
            load_env_file(candidate)


def read_text_arg(text: str | None, text_file: str | None) -> str:
    if text and text_file:
        raise TelegramSendError("Use either --text or --text-file, not both.")
    if text_file:
        try:
            return Path(text_file).expanduser().read_text(encoding="utf-8")
        except OSError as exc:
            raise TelegramSendError(f"Cannot read text file: {text_file}: {exc}") from exc
    return text or ""


def keychain_get(service: str, account: str | None = None) -> str | None:
    if shutil.which("security") is None:
        return None
    cmd = ["security", "find-generic-password", "-s", service]
    if account:
        cmd += ["-a", account]
    cmd += ["-w"]
    try:
        value = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True).strip()
    except Exception:
        return None
    return value or None


def get_secret(env_name: str, service: str, account: str | None = None) -> str:
    load_runtime_env()
    value = os.environ.get(env_name)
    if value:
        return value
    value = keychain_get(service, account=account)
    if value:
        return value
    raise TelegramSendError(f"Missing Telegram credential: env {env_name} or secret service {service}.")


def normalized_account(value: str) -> str:
    return value.strip().lower().replace("_", "-").replace(" ", "-")


def expand_candidate(value: str) -> Path:
    return Path(os.path.expandvars(value)).expanduser()


def default_session_source(sender_account: str) -> Path | None:
    load_runtime_env()
    account_config = profile_config().get("sender_accounts", {}).get(sender_account, {})
    for raw_candidate in account_config.get("session_candidates", []):
        if not isinstance(raw_candidate, str):
            continue
        candidate = expand_profile_path(raw_candidate)
        if not candidate:
            continue
        if candidate.exists():
            return candidate
    return None


def session_source_help(sender_account: str) -> str:
    if sender_account == LEONARDO_ACCOUNT_ID:
        return (
            "Set --session-source, TELEGRAM_LEONARDO_CONCIERGE_SESSION, "
            "LEONARDO_CONCIERGE_TELEGRAM_SESSION, CONCIERGE_TELEGRAM_SESSION, "
            "or sender_accounts.leonardo-concierge.session_candidates in the profile config."
        )
    return "Set --session-source, TELEGRAM_SESSION_SOURCE, TELEGRAM_SESSION_PATH, or sender_accounts.default.session_candidates in the profile config."


def normalize_session_schema(path: Path) -> None:
    with sqlite3.connect(path) as conn:
        columns = [row[1] for row in conn.execute("pragma table_info(sessions)").fetchall()]
        if columns == ["dc_id", "server_address", "port", "auth_key", "takeout_id"]:
            return
        if columns == ["dc_id", "server_address", "port", "auth_key", "takeout_id", "tmp_auth_key"]:
            conn.executescript(
                """
                create table sessions_new (
                    dc_id integer primary key,
                    server_address text,
                    port integer,
                    auth_key blob,
                    takeout_id integer
                );
                insert or replace into sessions_new (dc_id, server_address, port, auth_key, takeout_id)
                    select dc_id, server_address, port, auth_key, takeout_id from sessions;
                drop table sessions;
                alter table sessions_new rename to sessions;
                """
            )
            return
        raise TelegramSendError(f"Unsupported Telegram session schema: {columns}")


def prepare_work_session(source: Path, requested_work: str | None = None) -> PreparedSession:
    if not source.exists():
        raise TelegramSendError(f"Telegram session source not found: {source}")
    if requested_work:
        work = Path(requested_work).expanduser()
        work.parent.mkdir(parents=True, exist_ok=True)
        owns_parent_dir = False
    else:
        work = Path(tempfile.mkdtemp(prefix="telegram-send-")) / "telegram.session"
        owns_parent_dir = True
    prepared = PreparedSession(path=work, owns_parent_dir=owns_parent_dir)
    try:
        shutil.copy2(source, work)
        os.chmod(work, 0o600)
        normalize_session_schema(work)
    except Exception:
        cleanup_work_session(prepared)
        raise
    return prepared


def cleanup_work_session(work_session: PreparedSession | Path) -> list[str]:
    if isinstance(work_session, PreparedSession):
        work = work_session.path
        owns_parent_dir = work_session.owns_parent_dir
    else:
        work = work_session
        owns_parent_dir = False
    warnings: list[str] = []
    for candidate in (work, Path(f"{work}-journal"), Path(f"{work}-wal"), Path(f"{work}-shm")):
        try:
            candidate.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            warnings.append(f"could not remove {candidate.name}: {exc.__class__.__name__}")
    if owns_parent_dir:
        try:
            shutil.rmtree(work.parent)
        except FileNotFoundError:
            pass
        except OSError as exc:
            warnings.append(f"could not remove temporary session directory: {exc.__class__.__name__}")
    return warnings


def message_id(result: Any) -> int | list[int] | None:
    if result is None:
        return None
    if isinstance(result, list):
        return [getattr(item, "id", None) for item in result]
    return getattr(result, "id", None)


def split_targets(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        for part in value.split(","):
            clean = part.strip()
            if clean:
                out.append(clean)
    return out


def is_owner_recipient(value: str) -> bool:
    normalized = value.strip().lower()
    return normalized in owner_aliases()


def owner_aliases() -> set[str]:
    aliases = set(DEFAULT_OWNER_ALIASES)
    configured = profile_config().get("owner_aliases", [])
    if isinstance(configured, list):
        for alias in configured:
            if isinstance(alias, str) and alias.strip():
                aliases.add(alias.strip().lower())
    return aliases


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


SENSITIVE_FILENAME_PARTS = {
    ".env",
    "credential",
    "credentials",
    "id_rsa",
    "private_key",
    "secret",
    "secrets",
    "token",
}
SENSITIVE_FILENAME_SUFFIXES = {".key", ".pem", ".p12", ".pfx"}
SENSITIVE_TEXT_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"), "private-key block"),
    (re.compile(r"\b(api[_-]?key|api[_-]?secret|access[_-]?token|auth[_-]?token|bot[_-]?token)\b\s*[:=]", re.IGNORECASE), "credential assignment"),
    (re.compile(r"\b(password|passwd|secret)\b\s*[:=]", re.IGNORECASE), "password or secret assignment"),
    (re.compile(r"\bTELEGRAM_API_(ID|HASH)\b"), "telegram api credential"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "api key token shape"),
]


def scan_sensitive_attachment(path: Path) -> list[str]:
    hits: list[str] = []
    lowered_name = path.name.lower()
    if lowered_name in SENSITIVE_FILENAME_PARTS or any(part in lowered_name for part in SENSITIVE_FILENAME_PARTS):
        hits.append("sensitive filename")
    if path.suffix.lower() in SENSITIVE_FILENAME_SUFFIXES:
        hits.append("sensitive filename suffix")
    try:
        with path.open("rb") as handle:
            sample = handle.read(1024 * 1024)
    except OSError:
        return hits
    text = sample.decode("utf-8", errors="ignore")
    for pattern, label in SENSITIVE_TEXT_PATTERNS:
        if pattern.search(text):
            hits.append(label)
    return sorted(set(hits))


def attachment_records(paths: list[str], allow_sensitive: bool = False, authorization_note: str = "") -> list[Attachment]:
    records = []
    for raw in paths:
        path = Path(raw).expanduser()
        if not path.exists() or not path.is_file():
            raise TelegramSendError(f"Attachment not found or not a file: {raw}")
        sensitive_hits = scan_sensitive_attachment(path)
        if sensitive_hits and not allow_sensitive:
            raise TelegramSendError(
                "Attachment may contain sensitive material "
                f"({', '.join(sensitive_hits)}): {path.name}. "
                "Use --allow-sensitive-attachment with --sensitive-authorization-note only when explicitly authorized."
            )
        if sensitive_hits and not authorization_note.strip():
            raise TelegramSendError("--sensitive-authorization-note is required when allowing sensitive attachments.")
        records.append(Attachment(path=path, sha256=sha256_file(path), size=path.stat().st_size, sensitive_hits=sensitive_hits))
    return records


def resolve_sender_account(args: argparse.Namespace, copy_to: list[str]) -> str:
    requested = normalized_account(args.sender_account or "auto")
    if requested == "auto":
        return LEONARDO_ACCOUNT_ID if copy_to else "default"
    aliases = {
        "leonardo": LEONARDO_ACCOUNT_ID,
        "concierge": LEONARDO_ACCOUNT_ID,
        "leonardo-concierge": LEONARDO_ACCOUNT_ID,
        "default": "default",
        "watcher": "default",
    }
    if requested not in aliases:
        raise TelegramSendError(f"Unsupported --sender-account: {args.sender_account}")
    return aliases[requested]


def sender_account_display(sender_account: str) -> str:
    account_config = profile_config().get("sender_accounts", {}).get(sender_account, {})
    display = account_config.get("display")
    if isinstance(display, str) and display.strip():
        return display.strip()
    if sender_account == LEONARDO_ACCOUNT_ID:
        return LEONARDO_ACCOUNT_DISPLAY
    return "Default Telegram session"


def build_copy_message(plan: dict[str, Any], recipient: str | None = None) -> str:
    recipients = recipient or ", ".join(plan["recipients"])
    account = plan["sender_account_display"]
    if plan["text"]:
        return f"Copy of Telegram message sent to {recipients} using Telegram account {account}:\n\n{plan['text']}"
    return f"Copy of Telegram attachment send to {recipients} using Telegram account {account}. Attachments follow."


def build_plan(args: argparse.Namespace) -> dict[str, Any]:
    text = read_text_arg(args.text, args.text_file)
    if not text and not args.attach:
        raise TelegramSendError("Nothing to send: provide --text, --text-file, or --attach.")
    if args.preserve_session_work and not (args.preserve_session_work_note or "").strip():
        raise TelegramSendError("--preserve-session-work-note is required when --preserve-session-work is used.")

    recipients = split_targets(args.to)
    if not recipients:
        raise TelegramSendError("At least one --to recipient is required.")

    copy_to = [] if args.no_copy else split_targets(args.copy_to or [DEFAULT_COPY_TO])
    if args.no_copy:
        non_owner_recipients = [recipient for recipient in recipients if not is_owner_recipient(recipient)]
        if non_owner_recipients:
            raise TelegramSendError("--no-copy is not allowed for non-owner recipients; Pafi copy is mandatory.")
    elif any(not is_owner_recipient(recipient) for recipient in recipients) and not any(is_owner_recipient(recipient) for recipient in copy_to):
        raise TelegramSendError("--copy-to for non-owner recipients must include @callmepafi.")
    sender_account = resolve_sender_account(args, copy_to)
    if copy_to and sender_account != LEONARDO_ACCOUNT_ID:
        raise TelegramSendError("Any --copy-to workflow must use --sender-account leonardo-concierge.")
    attachments = attachment_records(
        args.attach or [],
        allow_sensitive=args.allow_sensitive_attachment,
        authorization_note=args.sensitive_authorization_note or "",
    )
    source = Path(args.session_source).expanduser() if args.session_source else default_session_source(sender_account)

    plan = {
        "created_at": now_iso(),
        "mode": "dry-run" if args.dry_run else "live",
        "sender_account": sender_account,
        "sender_account_display": sender_account_display(sender_account),
        "recipients": recipients,
        "copy_to": copy_to,
        "copy_required": not args.no_copy and bool(copy_to),
        "text": text,
        "text_chars": len(text),
        "caption": args.caption or "",
        "copy_waiver_reason": args.copy_waiver_reason or "",
        "ledger": {"result_json": args.result_json or "", "log_md": args.log_md or ""},
        "attachments": [
            {
                "path": str(item.path),
                "filename": item.path.name,
                "sha256": item.sha256,
                "size": item.size,
                "sensitive_hits": item.sensitive_hits,
            }
            for item in attachments
        ],
        "sensitive_attachment_authorization_note": args.sensitive_authorization_note or "",
        "session_work_preserved": bool(args.preserve_session_work),
        "session_work_preservation_note": args.preserve_session_work_note or "",
        "session_source": "present" if source else None,
        "_session_source_path": str(source) if source else None,
    }
    plan["copy_message_text"] = build_copy_message(plan) if copy_to else ""
    return plan


def public_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if not key.startswith("_")}


def write_json(path: str | None, payload: dict[str, Any]) -> None:
    if not path:
        return
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(public_payload(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_markdown(path: str | None, payload: dict[str, Any]) -> None:
    if not path:
        return
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Telegram Delivery Log",
        "",
        f"Date: {payload.get('created_at')}",
        f"Mode: {payload.get('mode')}",
        f"Status: {payload.get('status')}",
        f"Sender account: {payload.get('sender_account_display', '')}",
        "",
        "## Recipients",
        "",
    ]
    for recipient in payload.get("recipients", []):
        lines.append(f"- Primary: `{recipient}`")
    for recipient in payload.get("copy_to", []):
        lines.append(f"- Copy: `{recipient}`")
    lines += ["", "## Message IDs", ""]
    for item in payload.get("send_results", []):
        lines.append(f"- `{item.get('kind')}` `{item.get('recipient')}` text=`{item.get('text_message_id')}` docs=`{item.get('document_message_ids')}`")
    lines += ["", "## Attachments", ""]
    for item in payload.get("attachments", []):
        lines.append(f"- `{item.get('filename')}` sha256=`{item.get('sha256')}` size=`{item.get('size')}`")
    lines += ["", "## Exact Message", "", "```text", payload.get("text", ""), "```", ""]
    if payload.get("copy_message_text"):
        lines += ["## Exact Copy Message", "", "```text", payload.get("copy_message_text", ""), "```", ""]
    if payload.get("cleanup_warnings"):
        lines += ["## Cleanup Warnings", ""]
        for warning in payload.get("cleanup_warnings", []):
            lines.append(f"- {warning}")
        lines.append("")
    if payload.get("session_work_preserved"):
        lines += [
            "## Session Work Preservation",
            "",
            "Copied MTProto work session was preserved by explicit debug flag.",
            f"Note: {payload.get('session_work_preservation_note', '')}",
            "",
        ]
    target.write_text("\n".join(lines), encoding="utf-8")


async def send_live(args: argparse.Namespace, plan: dict[str, Any]) -> dict[str, Any]:
    try:
        from telethon import TelegramClient
    except ModuleNotFoundError as exc:
        raise TelegramSendError("Telethon is not installed. Use scripts/run_send_telegram.sh or install telethon.") from exc

    source_text = plan.get("_session_source_path")
    if not source_text:
        raise TelegramSendError(f"No Telegram session source found. {session_source_help(plan['sender_account'])}")
    work_session = prepare_work_session(Path(source_text), args.session_work)
    cleanup_warnings: list[str] = []

    try:
        try:
            try:
                api_id = int(get_secret("TELEGRAM_API_ID", args.api_id_service, args.keychain_account))
            except ValueError as exc:
                raise TelegramSendError("Telegram API ID is not an integer.") from exc
            api_hash = get_secret("TELEGRAM_API_HASH", args.api_hash_service, args.keychain_account)
            client = TelegramClient(str(work_session.path), api_id, api_hash)
            await with_timeout(client.connect(), args.timeout_seconds, "Telegram connect")
            send_results: list[dict[str, Any]] = []
            try:
                authorized = await with_timeout(client.is_user_authorized(), args.timeout_seconds, "Telegram authorization check")
                if not authorized:
                    raise TelegramSendError("Telegram session is not authorized.")
                me = await with_timeout(client.get_me(), args.timeout_seconds, "Telegram account lookup")
                account = getattr(me, "username", None) or getattr(me, "first_name", None) or str(getattr(me, "id", "unknown"))
                plan["channel_account"] = f"Telegram MTProto, {account}"
                for primary_recipient in plan["recipients"]:
                    await send_payload(client, args, plan, send_results, "primary", primary_recipient, plan["text"])
                    for copy_recipient in plan["copy_to"]:
                        copy_text = build_copy_message(plan, primary_recipient)
                        await send_payload(client, args, plan, send_results, "copy", copy_recipient, copy_text)
            finally:
                try:
                    await asyncio.wait_for(client.disconnect(), timeout=min(args.timeout_seconds, 10))
                except Exception:
                    pass
        finally:
            if not args.preserve_session_work:
                cleanup_warnings = cleanup_work_session(work_session)
    except TelegramSendError as exc:
        if cleanup_warnings:
            plan["cleanup_warnings"] = cleanup_warnings
            if exc.payload:
                exc.payload["cleanup_warnings"] = cleanup_warnings
        raise
    plan["send_results"] = send_results
    if args.preserve_session_work:
        plan["session_work_preserved"] = True
        plan["session_work_preservation_warning"] = "Copied MTProto work session preserved by explicit debug flag."
    if cleanup_warnings:
        plan["cleanup_warnings"] = cleanup_warnings
        plan["status"] = "partial_failure"
        plan["error"] = "Live send completed but session cleanup reported warnings."
    else:
        plan["status"] = "sent"
    return plan


async def send_payload(
    client: Any,
    args: argparse.Namespace,
    plan: dict[str, Any],
    send_results: list[dict[str, Any]],
    kind: str,
    recipient: str,
    outbound_text: str,
) -> None:
    record: dict[str, Any] = {"kind": kind, "recipient": recipient}
    try:
        if outbound_text:
            result = await with_timeout(
                client.send_message(recipient, outbound_text, parse_mode=None),
                args.timeout_seconds,
                f"Telegram text send to {recipient}",
            )
            record["text_message_id"] = message_id(result)
            record["copy_notice_inserted"] = kind == "copy"
        doc_ids = []
        for attachment in plan["attachments"]:
            result = await with_timeout(
                client.send_file(
                    recipient,
                    attachment["path"],
                    caption=plan["caption"] or None,
                    force_document=True,
                    parse_mode=None,
                ),
                args.timeout_seconds,
                f"Telegram document send to {recipient}",
            )
            doc_ids.append(message_id(result))
        record["document_message_ids"] = doc_ids
        send_results.append(record)
        plan["send_results"] = send_results
    except Exception as exc:
        record["error"] = str(exc)
        send_results.append(record)
        plan["send_results"] = send_results
        plan["status"] = "partial_failure"
        plan["error"] = f"Live send failed for {kind} recipient {recipient}: {exc}"
        raise TelegramSendError(plan["error"], payload=plan) from exc


async def with_timeout(awaitable: Any, timeout_seconds: int, label: str) -> Any:
    try:
        return await asyncio.wait_for(awaitable, timeout=timeout_seconds)
    except asyncio.TimeoutError as exc:
        raise TelegramSendError(f"{label} timed out after {timeout_seconds} seconds.") from exc


def ensure_live_ledger_paths(args: argparse.Namespace) -> None:
    if not args.live:
        return
    ledger_dir = Path(os.environ.get("TELEGRAM_SEND_LEDGER_DIR", Path.home() / ".local" / "share" / "telegram-send" / "ledger")).expanduser()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if not args.result_json:
        args.result_json = str(ledger_dir / f"{stamp}-result.json")
    if not args.log_md:
        args.log_md = str(ledger_dir / f"{stamp}-delivery-log.md")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send Telegram messages/documents with dry-run, owner copy, and delivery ledger.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Plan and validate only; no network send.")
    mode.add_argument("--live", action="store_true", help="Perform the live Telegram send.")
    parser.add_argument("--to", action="append", default=[], help="Primary Telegram recipient handle/chat. Repeat or comma-separate.")
    parser.add_argument("--copy-to", action="append", help=f"Copy recipient. Defaults to {DEFAULT_COPY_TO}.")
    parser.add_argument("--no-copy", action="store_true", help="Disable copy. Use only for owner-only self-tests or explicitly approved cases.")
    parser.add_argument("--copy-waiver-reason", help=argparse.SUPPRESS)
    parser.add_argument("--sender-account", default="auto", help="Sender account: auto, leonardo-concierge, or default. Copy workflows require leonardo-concierge.")
    parser.add_argument("--text")
    parser.add_argument("--text-file")
    parser.add_argument("--attach", action="append", default=[])
    parser.add_argument("--caption")
    parser.add_argument("--allow-sensitive-attachment", action="store_true", help="Allow attachment preflight hits only when the exact send is explicitly authorized.")
    parser.add_argument("--sensitive-authorization-note", help="Required note when --allow-sensitive-attachment is used for a flagged file.")
    parser.add_argument("--result-json")
    parser.add_argument("--log-md")
    parser.add_argument("--session-source")
    parser.add_argument("--session-work")
    parser.add_argument("--preserve-session-work", action="store_true", help="Debug only: keep copied MTProto work session after live send.")
    parser.add_argument("--preserve-session-work-note", help="Required note when --preserve-session-work is used.")
    parser.add_argument("--timeout-seconds", type=positive_int, default=60)
    parser.add_argument("--api-id-service", default="TELEGRAM_API_ID")
    parser.add_argument("--api-hash-service", default="TELEGRAM_API_HASH")
    parser.add_argument("--keychain-account")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.live:
        args.dry_run = True
    ensure_live_ledger_paths(args)
    try:
        plan = build_plan(args)
        if args.dry_run:
            plan["status"] = "dry_run_ok"
            write_json(args.result_json, plan)
            write_markdown(args.log_md, plan)
            print(json.dumps(public_payload(plan), indent=2, sort_keys=True))
            return 0
        result = asyncio.run(send_live(args, plan))
        write_json(args.result_json, result)
        write_markdown(args.log_md, result)
        print(json.dumps(public_payload(result), indent=2, sort_keys=True))
        return 0
    except TelegramSendError as exc:
        payload = exc.payload or {"created_at": now_iso(), "status": "error", "error": str(exc)}
        write_json(getattr(args, "result_json", None), payload)
        write_markdown(getattr(args, "log_md", None), payload)
        print(json.dumps(public_payload(payload), indent=2, sort_keys=True))
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
