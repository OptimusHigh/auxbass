"""
TG Player Bot - External Music Ingestion Handler
Handles URL messages from supported music platforms (SoundCloud, etc.)
"""
import re
import time
import logging
import asyncio
from typing import Optional

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy import select

from shared.database import get_session
from shared.models import User, Track, UserLibrary
from shared.config import get_settings
from bot.services.tracks import track_service
from bot.services.ingestion import (
    provider_registry,
    job_manager,
    IngestionPipeline,
    EntityType,
    JobStatus,
    IngestionJob,
)
from bot.services.ingestion.pipeline import _find_existing_track, _find_existing_tracks_batch
from bot.services.ingestion.errors import format_ingestion_error
from bot.handlers.menu_keyboards import get_webapp_keyboard, get_deep_link_keyboard
from bot.services.delivery import deliver_single_track, get_track_player_button

logger = logging.getLogger(__name__)
settings = get_settings()
router = Router()

URL_EXTRACT_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


async def _ensure_user_exists(user_id: int, username: Optional[str], first_name: Optional[str], last_name: Optional[str]):
    """Ensure user record exists in DB."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if not user:
            user = User(
                id=user_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
            )
            session.add(user)
            await session.commit()


@router.message(F.text, F.text.regexp(r"https?://(?:(?:(?:m|www|music)\.)?(?:soundcloud\.com|on\.soundcloud\.com|open\.spotify\.com|spotify\.link|youtube\.com|youtu\.be)|music\.yandex\.(?:ru|com|by|kz|uz))/\S+"))
async def handle_music_url_message(message: Message):
    """Detect and process external music URLs sent to the bot."""
    match = URL_EXTRACT_PATTERN.search(message.text)
    if not match:
        return

    url = match.group(0).strip()
    provider = provider_registry.find_provider(url)
    if not provider:
        return

    user = message.from_user
    if not user:
        return

    await _ensure_user_exists(user.id, user.username, user.first_name, user.last_name)

    status_msg = await message.reply(
        f"🔍 <i>Анализирую ссылку {provider.name.title()}...</i>",
        parse_mode="HTML"
    )

    try:
        entity = await provider.resolve_entity(url)
    except Exception as e:
        logger.warning(f"Failed to resolve URL {url}: {e}")
        friendly_err = format_ingestion_error(e, provider.name)
        await status_msg.edit_text(
            f"❌ {friendly_err}",
            parse_mode="HTML"
        )
        return

    # Create background job
    job = await job_manager.create_job(
        user_id=user.id,
        url=url,
        provider_name=provider.name,
        entity_type=entity.entity_type.value,
        title=entity.title,
        total_tracks=entity.track_count,
        author=entity.author,
        cover_url=entity.cover_url,
        raw_data=entity.raw_data,
    )

    # 1. Single track flow
    if entity.entity_type == EntityType.TRACK:
        existing = await _find_existing_track(
            entity.title,
            entity.author or "",
            duration=None,
            allow_chunk=False,
            url=url,
            require_streamable=True,
        )
        if existing:
            async with get_session() as session:
                in_lib = await session.scalar(
                    select(UserLibrary.id).where(
                        UserLibrary.user_id == user.id,
                        UserLibrary.track_id == existing.id,
                    )
                )
            if in_lib:
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Перекачать с заменой", callback_data=f"ing_dup:{job.id}:redownload")],
                    [InlineKeyboardButton(text="➕ Добавить ещё раз", callback_data=f"ing_dup:{job.id}:duplicate")],
                    [InlineKeyboardButton(text="❌ Ничего не делать", callback_data=f"ing_dup:{job.id}:cancel")],
                ])
                status_text = (
                    f"🎵 <b>{entity.author} — {entity.title}</b>\n\n"
                    f"Этот трек уже есть в вашей библиотеке. Что сделать?"
                )
            else:
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="📥 Взять из базы", callback_data=f"ing_dup:{job.id}:reuse")],
                    [InlineKeyboardButton(text="🔄 Перекачать заново", callback_data=f"ing_dup:{job.id}:redownload")],
                    [InlineKeyboardButton(text="❌ Ничего не делать", callback_data=f"ing_dup:{job.id}:cancel")],
                ])
                status_text = (
                    f"🎵 <b>{entity.author} — {entity.title}</b>\n\n"
                    f"Этот трек уже найден в общей базе. Что сделать?"
                )
            await status_msg.edit_text(status_text, reply_markup=kb, parse_mode="HTML")
            return

        await _run_single_track_job(
            bot=message.bot,
            chat_id=message.chat.id,
            reply_to_message_id=message.message_id,
            user_id=user.id,
            status_msg=status_msg,
            job=job,
        )
        return

    # 2. Playlist / Album flow
    try:
        tracks_meta = await provider.fetch_tracklist(entity)
    except Exception:
        tracks_meta = []

    if tracks_meta:
        existing_list = await _find_existing_tracks_batch(tracks_meta, require_streamable=True)
        dup_count = sum(1 for item in existing_list if item is not None)
        if dup_count > 0:
            is_album = (entity.entity_type == EntityType.ALBUM)
            type_label = "Альбом" if is_album else "Плейлист"
            type_icon = "💿" if is_album else "📁"
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📥 Взять найденные из базы", callback_data=f"ing_dup:{job.id}:reuse")],
                [InlineKeyboardButton(text="⏭ Пропустить дубликаты", callback_data=f"ing_dup:{job.id}:skip")],
                [InlineKeyboardButton(text="🔄 Перекачать все заново", callback_data=f"ing_dup:{job.id}:redownload")],
                [InlineKeyboardButton(text="➕ Добавить дубликаты ещё раз", callback_data=f"ing_dup:{job.id}:duplicate")],
                [InlineKeyboardButton(text="❌ Ничего не делать", callback_data=f"ing_dup:{job.id}:cancel")],
            ])
            await status_msg.edit_text(
                f"{type_icon} <b>{entity.title}</b>\n"
                f"👤 Автор: <b>{entity.author}</b>\n"
                f"🎵 Треков: <b>{len(tracks_meta)}</b>, уже в базе: <b>{dup_count}</b>\n\n"
                f"Выберите действие для уже найденных треков {type_label.lower()}а:",
                reply_markup=kb,
                parse_mode="HTML",
            )
            return

    await _run_collection_job(
        bot=message.bot,
        status_msg=status_msg,
        job=job,
    )


async def _run_single_track_job(
    bot,
    chat_id: int,
    reply_to_message_id: Optional[int],
    user_id: int,
    status_msg: Message,
    job: IngestionJob,
):
    """Execute single track ingestion job and deliver result to chat."""
    author = job.author or ""
    title = job.title
    provider_name = job.provider_name

    await status_msg.edit_text(
        f"⏳ <b>Обрабатываю:</b> {author} — {title}...\n"
        f"<i>Добавление в библиотеку Auxbass</i>",
        parse_mode="HTML"
    )

    pipeline = IngestionPipeline(bot)
    task = asyncio.create_task(pipeline.execute_job(job))
    job_manager.register_task(job.id, task)

    try:
        await task
    except Exception as e:
        logger.error(f"Track ingestion task crashed: {e}")

    if job.status == JobStatus.COMPLETED and job.imported_track_ids:
        track_id = job.imported_track_ids[0]
        if job.uploaded_chat_id == chat_id and job.uploaded_message_id:
            try:
                caption = (
                    f"🎧 <b>{author} — {title}</b>\n\n"
                    f"☁️ <i>{provider_name.title()}</i>"
                )
                await bot.edit_message_caption(
                    chat_id=chat_id,
                    message_id=job.uploaded_message_id,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=get_track_player_button(track_id),
                )
            except Exception as e:
                logger.debug(f"Could not edit caption on uploaded audio: {e}")

            try:
                await status_msg.delete()
            except Exception:
                pass
        else:
            delivered = await deliver_single_track(
                bot=bot,
                chat_id=chat_id,
                track_id=track_id,
                user_id=user_id,
                reply_to_message_id=reply_to_message_id,
                send_failure_message=False,
            )
            if delivered:
                try:
                    await status_msg.delete()
                except Exception:
                    pass
            else:
                re_sourced = False
                try:
                    async with get_session() as s:
                        t = await s.get(Track, track_id)
                        is_dead = bool(t and t.is_unavailable)

                    if is_dead:
                        logger.info(f"[Ingestion] Existing track {track_id} had dead file_id. Auto re-sourcing audio stream...")
                        await status_msg.edit_text(
                            f"⏳ <b>Восстанавливаю аудиопоток:</b> {author} — {title}...\n"
                            f"<i>Старая ссылка Telegram устарела, скачиваю свежий поток</i>",
                            parse_mode="HTML"
                        )
                        fixed_track = await track_service.re_source_audio(
                            bot=bot,
                            track_id=track_id,
                            user_id=user_id,
                            target_chat_id=chat_id,
                        )
                        if fixed_track:
                            re_sourced = True
                except Exception as re_err:
                    logger.error(f"[Ingestion] Auto re-source failed for track {track_id}: {re_err}")

                if re_sourced:
                    try:
                        await status_msg.delete()
                    except Exception:
                        pass
                else:
                    await status_msg.edit_text(
                        f"✅ <b>Трек добавлен в библиотеку!</b>\n\n"
                        f"🎵 <b>{author} — {title}</b>\n"
                        f"☁️ Источник: <i>{provider_name.title()}</i>",
                        reply_markup=get_deep_link_keyboard(f"track_{track_id}", "▶️ Слушать в плеере"),
                        parse_mode="HTML"
                    )
    elif job.status == JobStatus.COMPLETED and job.skipped_tracks > 0:
        await status_msg.edit_text("⏭ Трек пропущен.", parse_mode="HTML")
    else:
        err = job.error_message or "Не удалось обработать аудиофайл"
        await status_msg.edit_text(
            f"❌ Ошибка при импорте трека: {err}",
            parse_mode="HTML"
        )


async def _run_collection_job(bot, status_msg: Message, job: IngestionJob):
    """Execute album or playlist ingestion job with live progress."""
    is_album = (job.entity_type == EntityType.ALBUM.value)
    type_label = "Альбом" if is_album else "Плейлист"
    type_icon = "💿" if is_album else "📁"

    trunc_note = ""
    if job.raw_data and job.raw_data.get("_truncated_from"):
        orig_count = job.raw_data["_truncated_from"]
        trunc_note = f"\n⚠️ <i>Для защиты аккаунта от ограничений YouTube импортируются первые {job.total_tracks} из {orig_count} треков.</i>"

    await status_msg.edit_text(
        f"{type_icon} <b>{job.title}</b>\n"
        f"👤 Автор: <b>{job.author}</b>\n"
        f"🎵 Найдено треков: <b>{job.total_tracks}</b>{trunc_note}\n\n"
        f"⏳ <i>Начинаю импорт {type_label.lower()}а в библиотеку Auxbass...</i>",
        parse_mode="HTML"
    )

    last_edit_time = 0

    async def on_progress(updated_job: IngestionJob):
        nonlocal last_edit_time
        now = time.time()
        if now - last_edit_time < 3.0 and updated_job.status == JobStatus.IN_PROGRESS:
            return

        last_edit_time = now
        pct = updated_job.progress_percent
        cur = updated_job.current_track_title or ""

        text = (
            f"{type_icon} <b>Импорт {type_label.lower()}а: {job.title}</b>\n"
            f"📊 Прогресс: <b>{updated_job.processed_tracks}/{updated_job.total_tracks}</b> ({pct}%)\n"
        )
        if cur:
            text += f"🎵 Текущий: <i>{cur[:50]}</i>\n"

        try:
            await status_msg.edit_text(text, parse_mode="HTML")
        except TelegramBadRequest:
            pass

    pipeline = IngestionPipeline(bot)
    task = asyncio.create_task(pipeline.execute_job(job, progress_callback=on_progress))
    job_manager.register_task(job.id, task)

    async def wait_and_finish():
        try:
            await task
        except Exception as e:
            logger.error(f"Playlist ingestion error: {e}")

        if job.status == JobStatus.COMPLETED:
            kb_rows = []
            bot_user = settings.bot_username or "tg_player_bot"

            if job.album_id:
                kb_rows.append([
                    InlineKeyboardButton(
                        text="💿 Открыть альбом",
                        url=f"https://t.me/{bot_user}?startapp=album_{job.album_id}"
                    )
                ])

            if job.playlist_id:
                kb_rows.append([
                    InlineKeyboardButton(
                        text="📁 Открыть плейлист",
                        url=f"https://t.me/{bot_user}?startapp=playlist_{job.playlist_id}"
                    )
                ])
                kb_rows.append([
                    InlineKeyboardButton(
                        text="📥 Скачать треки в чат",
                        callback_data=f"download_playlist:{job.playlist_id}"
                    )
                ])
            elif not job.album_id:
                kb_rows = get_webapp_keyboard().inline_keyboard

            kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
            try:
                await status_msg.edit_text(
                    f"✅ <b>{type_label} успешно импортирован!</b>\n\n"
                    f"{type_icon} <b>{job.title}</b>\n"
                    f"👤 Автор: <b>{job.author}</b>\n"
                    f"🎵 Добавлено треков: <b>{len(job.imported_track_ids)}</b> из {job.total_tracks}\n"
                    f"☁️ Источник: <i>{job.provider_name.title()}</i>",
                    reply_markup=kb,
                    parse_mode="HTML"
                )
            except TelegramBadRequest:
                pass
        else:
            try:
                await status_msg.edit_text(
                    f"⚠️ Импорт завершён с ошибками.\n"
                    f"Успешно: {job.processed_tracks}/{job.total_tracks}\n"
                    f"Ошибка: {job.error_message or 'Неизвестная ошибка'}",
                    parse_mode="HTML"
                )
            except TelegramBadRequest:
                pass

    asyncio.create_task(wait_and_finish())


@router.callback_query(F.data.startswith("ing_dup:"))
async def handle_duplicate_choice(callback: CallbackQuery):
    """Handle user's choice when duplicate track(s) are found in DB."""
    parts = callback.data.split(":", 2)
    if len(parts) != 3:
        await callback.answer("Некорректные данные", show_alert=True)
        return

    _, job_id, action = parts
    job = job_manager.get_job(job_id)
    if not job:
        await callback.answer("Задача устарела, отправьте ссылку заново", show_alert=True)
        return

    if job.user_id != callback.from_user.id:
        await callback.answer("Эта кнопка не для вас", show_alert=True)
        return

    if job.status != JobStatus.PENDING:
        await callback.answer("Импорт уже запущен или завершён")
        return

    if action == "cancel":
        await job_manager.cancel_job_async(job.id)
        await callback.answer("Отменено")
        try:
            await callback.message.edit_text("⏭ Импорт отменён.", parse_mode="HTML")
        except TelegramBadRequest:
            pass
        return

    if action not in ("reuse", "skip", "redownload", "duplicate"):
        await callback.answer("Неизвестное действие", show_alert=True)
        return

    job.duplicate_action = action
    await callback.answer()

    if job.entity_type == EntityType.TRACK.value:
        await _run_single_track_job(
            bot=callback.bot,
            chat_id=callback.message.chat.id,
            reply_to_message_id=None,
            user_id=callback.from_user.id,
            status_msg=callback.message,
            job=job,
        )
    else:
        await _run_collection_job(
            bot=callback.bot,
            status_msg=callback.message,
            job=job,
        )
