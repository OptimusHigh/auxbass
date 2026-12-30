"""
TG Player Bot - Community Channel Handlers

Handles:
- Connecting a Telegram channel as a public Community (admin-verified)
- Switching community kind (artist / public)
- Receiving live channel_post & edited_channel_post updates for registered communities
"""
import html
import logging

from aiogram import Router, F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import BaseFilter
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from shared.config import get_settings
from shared.database import get_session
from shared.models import Community, CommunityKind
from bot.services.communities import community_service

router = Router(name="community_posts")
logger = logging.getLogger(__name__)
settings = get_settings()


class IsCommunityChannelFilter(BaseFilter):
    """Matches messages arriving in an active Community Telegram channel."""

    async def __call__(self, message: Message) -> bool:
        if not message.chat or message.chat.type != "channel":
            return False
        return await community_service.is_community_chat(message.chat.id)


def _community_connected_keyboard(community: Community) -> InlineKeyboardMarkup:
    base_url = settings.webapp_url.rstrip("/")
    page_url = f"{base_url}/c/{community.slug}"
    toggle_kind = (
        CommunityKind.ARTIST.value
        if community.kind == CommunityKind.PUBLIC
        else CommunityKind.PUBLIC.value
    )
    toggle_label = (
        "🎤 Тип: Страница артиста"
        if toggle_kind == CommunityKind.ARTIST.value
        else "🏛 Тип: Тематический паблик"
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Открыть страницу паблика", web_app=WebAppInfo(url=page_url))],
        [InlineKeyboardButton(text=toggle_label, callback_data=f"comm:kind:{community.id}:{toggle_kind}")],
    ])


@router.callback_query(F.data.startswith("comm:connect:"))
async def cb_community_connect(callback: CallbackQuery):
    """Connect a Telegram channel as a public Community (admin-only)."""
    raw_id = callback.data.split(":", 2)[2]
    try:
        channel_id = int(raw_id)
    except ValueError:
        await callback.answer("Некорректный ID канала", show_alert=True)
        return

    community, err = await community_service.connect_channel(
        user_id=callback.from_user.id,
        channel_id=channel_id,
        bot=callback.bot,
    )
    if err or not community:
        await callback.message.edit_text(
            f"❌ <b>Не удалось подключить паблик</b>\n\n{html.escape(err or 'Неизвестная ошибка')}"
        )
        await callback.answer()
        return

    kind_text = "Страница артиста" if community.kind == CommunityKind.ARTIST else "Тематический паблик"
    await callback.message.edit_text(
        f"🏛 <b>Паблик подключён к AuxBass!</b>\n\n"
        f"📢 <b>{html.escape(community.title)}</b>\n"
        f"🔗 Ссылка: <code>/c/{html.escape(community.slug)}</code>\n"
        f"🏷 Тип: <b>{kind_text}</b>\n\n"
        f"• Все новые посты, картинки, ссылки и треки из канала теперь автоматически публикуются на стене паблика.\n"
        f"• Чтобы загрузить старую историю постов, откройте страницу паблика → «Управление» и загрузите файл <code>messages.html</code> из экспорта Telegram Desktop.",
        reply_markup=_community_connected_keyboard(community),
    )
    await callback.answer("Паблик подключён!")


@router.callback_query(F.data.startswith("comm:kind:"))
async def cb_community_toggle_kind(callback: CallbackQuery):
    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer()
        return
    try:
        comm_id = int(parts[2])
        new_kind = CommunityKind(parts[3])
    except Exception:
        await callback.answer()
        return

    async with get_session() as session:
        community = await session.get(Community, comm_id)
        if not community or community.owner_id != callback.from_user.id:
            await callback.answer("Нет прав", show_alert=True)
            return
        community.kind = new_kind
        await session.commit()
        await session.refresh(community)

    kind_text = "Страница артиста" if community.kind == CommunityKind.ARTIST else "Тематический паблик"
    await callback.message.edit_text(
        f"🏛 <b>Паблик обновлён</b>\n\n"
        f"📢 <b>{html.escape(community.title)}</b>\n"
        f"🔗 Ссылка: <code>/c/{html.escape(community.slug)}</code>\n"
        f"🏷 Тип: <b>{kind_text}</b>",
        reply_markup=_community_connected_keyboard(community),
    )
    await callback.answer("Тип обновлён")


@router.channel_post(~F.pinned_message, IsCommunityChannelFilter())
async def handle_community_channel_post(message: Message):
    """Capture live posts (text, links, photos, audio) in registered community channels."""
    try:
        await community_service.handle_live_channel_post(message)
    except Exception as e:
        logger.error(f"Error handling community channel post {message.message_id}: {e}", exc_info=True)


@router.edited_channel_post(IsCommunityChannelFilter())
async def handle_community_edited_post(message: Message):
    """Capture post text/caption edits in community channels, and allow audio router to also update Track."""
    try:
        await community_service.handle_edited_channel_post(message)
    except Exception as e:
        logger.error(f"Error handling edited community post {message.message_id}: {e}", exc_info=True)
    if message.audio:
        raise SkipHandler
