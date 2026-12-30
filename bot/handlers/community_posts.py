"""
TG Player Bot - Community Channel Handlers

Handles:
- /communities command & menu:communities section
- Guided connection via channel forward (FSM) or my_chat_member auto-prompt
- Switching community kind (artist / public)
- Receiving live channel_post & edited_channel_post updates for registered communities
"""
import html
import logging

from aiogram import Router, F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from sqlalchemy import select

from shared.config import get_settings
from shared.database import get_session
from shared.models import Community, CommunityKind
from bot.services.communities import community_service

router = Router(name="community_posts")
logger = logging.getLogger(__name__)
settings = get_settings()


class CommunityStates(StatesGroup):
    waiting_forward = State()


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
        [InlineKeyboardButton(text="🏛 Мои паблики", callback_data="menu:communities")],
    ])


async def show_communities_menu(target: Message | CallbackQuery, user_id: int, *, edit: bool = False):
    """Show user's communities and button to connect a new channel as community."""
    async with get_session() as session:
        rows = await session.execute(
            select(Community)
            .where(Community.owner_id == user_id, Community.is_active == True)
            .order_by(Community.created_at.desc())
        )
        my_comms = rows.scalars().all()

    base_url = settings.webapp_url.rstrip("/")
    buttons = []

    if my_comms:
        lines = ["🏛 <b>Ваши паблики и страницы авторов</b>\n"]
        for c in my_comms:
            kind_icon = "🎤" if c.kind == CommunityKind.ARTIST else "🏛"
            lines.append(f"{kind_icon} <b>{html.escape(c.title)}</b> — <code>/c/{html.escape(c.slug)}</code>")
            buttons.append([
                InlineKeyboardButton(
                    text=f"{kind_icon} {c.title[:28]}",
                    web_app=WebAppInfo(url=f"{base_url}/c/{c.slug}"),
                )
            ])
        lines.append("\nВы можете открыть любой паблик в плеере или подключить ещё один канал.")
        text = "\n".join(lines)
    else:
        text = (
            "🏛 <b>Паблики и страницы авторов</b>\n\n"
            "Превратите свой Telegram-канал в музыкальное сообщество со стеной постов, "
            "альбомами и треками — как в старом ВК.\n\n"
            "• Посты, фото, ссылки и музыка из канала автоматически попадают в плеер.\n"
            "• Старую историю можно загрузить за секунду через экспорт <code>messages.html</code>.\n"
            "• Подключить канал может только его администратор."
        )

    buttons.append([InlineKeyboardButton(text="➕ Подключить канал как паблик", callback_data="comm:setup")])
    buttons.append([
        InlineKeyboardButton(text="🌐 Каталог пабликов", web_app=WebAppInfo(url=f"{base_url}/friends?tab=communities")),
        InlineKeyboardButton(text="◀️ Меню", callback_data="menu:main"),
    ])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if isinstance(target, CallbackQuery) and edit:
        try:
            await target.message.edit_text(text, reply_markup=kb)
        except Exception:
            await target.message.answer(text, reply_markup=kb)
    elif isinstance(target, CallbackQuery):
        await target.message.answer(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


@router.message(Command("communities", "community"))
async def cmd_communities(message: Message, state: FSMContext):
    await state.clear()
    await show_communities_menu(message, message.from_user.id)


@router.callback_query(F.data == "menu:communities")
async def cb_menu_communities(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await show_communities_menu(callback, callback.from_user.id, edit=True)
    await callback.answer()


@router.callback_query(F.data == "comm:setup")
async def cb_community_setup(callback: CallbackQuery, state: FSMContext):
    bot_info = await callback.bot.get_me()
    await state.set_state(CommunityStates.waiting_forward)
    await callback.message.edit_text(
        "🏛 <b>Подключение канала как паблика</b>\n\n"
        f"1. Добавьте бота @{bot_info.username} администратором в ваш музыкальный Telegram-канал\n"
        "2. Бот сам предложит подключить канал, <b>или просто перешлите любой пост из этого канала прямо сюда</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="comm:setup_cancel")],
        ]),
    )
    await callback.answer()


@router.callback_query(F.data == "comm:setup_cancel")
async def cb_community_setup_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await show_communities_menu(callback, callback.from_user.id, edit=True)
    await callback.answer()


@router.message(CommunityStates.waiting_forward)
async def fsm_community_forward(message: Message, state: FSMContext):
    """Connect community by forwarding any message from an admin-owned Telegram channel."""
    if not message.forward_from_chat or message.forward_from_chat.type != "channel":
        await message.answer(
            "❌ Перешлите любое сообщение именно из вашего <b>Telegram-канала</b>.\n"
            "Убедитесь, что бот добавлен туда администратором.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Отмена", callback_data="comm:setup_cancel")],
            ]),
        )
        return

    channel_id = message.forward_from_chat.id
    community, err = await community_service.connect_channel(
        user_id=message.from_user.id,
        channel_id=channel_id,
        bot=message.bot,
    )
    if err or not community:
        await message.answer(
            f"❌ <b>Не удалось подключить паблик</b>\n\n{html.escape(err or 'Проверьте права администратора.')}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад к пабликам", callback_data="menu:communities")],
            ]),
        )
        return

    await state.clear()
    kind_text = "Страница артиста" if community.kind == CommunityKind.ARTIST else "Тематический паблик"
    await message.answer(
        f"🏛 <b>Паблик подключён к AuxBass!</b>\n\n"
        f"📢 <b>{html.escape(community.title)}</b>\n"
        f"🔗 Ссылка: <code>/c/{html.escape(community.slug)}</code>\n"
        f"🏷 Тип: <b>{kind_text}</b>\n\n"
        f"• Новые посты из канала будут появляться на стене автоматически.\n"
        f"• Старые посты можно импортировать на странице паблика: вкладка «Управление» → <code>messages.html</code>.",
        reply_markup=_community_connected_keyboard(community),
    )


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
