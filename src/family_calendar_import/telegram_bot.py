from __future__ import annotations

import logging
import mimetypes
import os
import tempfile
from pathlib import Path

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from dotenv import load_dotenv

from .orchestrator import CalendarImportError, import_family_calendar_photo
from .logging_config import setup_logging

# Load both local project env and Hermes-global env (without overriding existing vars)
load_dotenv()
load_dotenv(Path.home() / ".hermes" / ".env")

logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
# Accept either TELEGRAM_ALLOWED_CHAT_ID or TELEGRAM_ALLOWED_USERS for compatibility
ALLOWED_CHAT_ID = os.getenv("TELEGRAM_ALLOWED_CHAT_ID") or os.getenv("TELEGRAM_ALLOWED_USERS")
TEMP_DIR = Path(os.getenv("TELEGRAM_TEMP_DIR", tempfile.gettempdir()))
ALLOWED_DOCUMENT_MIME_PREFIXES = ("image/",)
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".heif", ".tiff", ".tif"}


def _guess_extension(file_name: str | None, mime_type: str | None, file_path: str | None) -> str:
    candidates = [file_name, file_path]
    for candidate in candidates:
        if candidate:
            suffix = Path(candidate).suffix
            if suffix:
                return suffix.lower()

    if mime_type:
        guessed = mimetypes.guess_extension(mime_type)
        if guessed:
            return guessed.lower()

    return ".jpg"


def _is_valid_image_file(file_name: str | None, mime_type: str | None) -> bool:
    if mime_type and mime_type.startswith("image/"):
        return True
    if file_name:
        ext = Path(file_name).suffix.lower()
        if ext in ALLOWED_IMAGE_EXTENSIONS:
            return True
    return False


async def import_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id if update.effective_chat else "unknown"
    logger.info("Received message in chat %s", chat_id)

    if not TELEGRAM_TOKEN:
        logger.error("Bot token not configured")
        await update.effective_chat.send_message("Bot token not configured")
        return
    if ALLOWED_CHAT_ID and str(chat_id) != ALLOWED_CHAT_ID:
        logger.warning("Unauthorized chat %s attempted to use the bot (allowed: %s)", chat_id, ALLOWED_CHAT_ID)
        await update.effective_chat.send_message("You are not authorized to use this bot.")
        return

    if not update.message:
        logger.warning("No message object in update")
        return

    file_id = None
    file_unique_id = None
    extension = ".jpg"

    if update.message.photo:
        photo = update.message.photo[-1]
        file_id = photo.file_id
        file_unique_id = photo.file_unique_id
        extension = ".jpg"
        logger.info("Photo received from chat %s, file_id=%s", chat_id, file_id)
    elif update.message.document and _is_valid_image_file(update.message.document.file_name, update.message.document.mime_type):
        document = update.message.document
        file_id = document.file_id
        file_unique_id = document.file_unique_id
        extension = _guess_extension(document.file_name, document.mime_type, None)
        logger.info("Document received from chat %s, file_id=%s, mime=%s", chat_id, file_id, document.mime_type)
    else:
        logger.info("No valid image attachment in message from chat %s", chat_id)
        await update.effective_chat.send_message(
            "Please attach a calendar image (photo or image document, including HEIC)."
        )
        return

    await update.effective_chat.send_chat_action(ChatAction.UPLOAD_PHOTO)
    logger.debug("Downloading file %s", file_id)
    file = await context.bot.get_file(file_id)

    if update.message.document:
        extension = _guess_extension(update.message.document.file_name, update.message.document.mime_type, file.file_path)

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    local_path = TEMP_DIR / f"calendar-{file_unique_id}{extension}"
    await file.download_to_drive(local_path)
    logger.info("Saved image to %s", local_path)
    await update.effective_chat.send_message("Processing your calendar image…")

    try:
        logger.info("Calling import_family_calendar_photo(%s)", local_path)
        summary = import_family_calendar_photo(str(local_path))
    except CalendarImportError as exc:
        logger.error("Calendar import failed: %s", exc, exc_info=True)
        await update.effective_chat.send_message(f"Import failed: {exc}")
        return
    except Exception as exc:
        logger.exception("Unexpected error during import: %s", exc)
        await update.effective_chat.send_message(f"Internal error: {exc}")
        return

    if not summary.detected_events:
        logger.info("No events detected in image %s", local_path)
        await update.effective_chat.send_message("No calendar events were detected in that image.")
        return

    logger.info("Import succeeded: %d event(s)", len(summary.detected_events))
    lines = [f"Imported {len(summary.detected_events)} event(s):"]
    for event, event_id in zip(summary.detected_events, summary.created_event_ids):
        lines.append(f"• {event.title} ({event.start_date} {event.start_time}) → {event_id}")
    await update.effective_chat.send_message("\n".join(lines))


def main() -> None:
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")

    setup_logging()
    logger.info("Starting Telegram bot")

    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("import_calendar", import_calendar))
    application.add_handler(MessageHandler(
        (filters.PHOTO | filters.Document.IMAGE | filters.Document.FileExtension(".heic") | filters.Document.FileExtension(".heif")) & (~filters.COMMAND),
        import_calendar,
    ))
    logger.info("Bot handlers registered; polling started")
    application.run_polling(drop_pending_updates=True, allowed_updates=["message"])


if __name__ == "__main__":
    main()
