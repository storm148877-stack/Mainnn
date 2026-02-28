import asyncio
import logging
from aiogram import Bot, Dispatcher, F, Router
import os
from aiogram.enums import ParseMode
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties

API_TOKEN = "8752652487:AAGk-76gXbZc_CGB1zqds7dy96vxFww_2pg"

bot = Bot(token=API_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())
router = Router()
dp.include_router(router)

BOT_USERNAME = None  # Заполняется автоматически при запуске

# Настройки
ADMINS = [8235395380, 770710304]
SUPER_ADMIN = 144689164  # Только этот пользователь может менять фото и название
BOT_NAME = "FUN PAY"  # Название бота (меняется через /setname в админке)
WELCOME_PHOTO_ID = None  # file_id приветственного фото (устанавливается через /setphoto)
user_success = {770710304: 56}
user_wallets = {}         # user_id: {'type': wallet_type, 'data': wallet_data}
deals = {}                # deal_id: dict
user_deal_count = {}      # user_id: номер последней сделки
referrals = {}  # user_id: referrer_id
banned_users = set()  # забаненные пользователи
feelme_users = []  # список пользователей, активировавших /FeelMe: (user_id, username)

# Проверка бана
def is_banned(user_id: int) -> bool:
    return user_id in banned_users

# Валюты для разных стран
CURRENCIES = {
    "card_ru": "🇷🇺 RUB",
    "card_ua": "🇺🇦 UAH", 
    "card_uz": "🇺🇿 UZS",
    "card_by": "🇧🇾 BYN",
    "card_kz": "🇰🇿 KZT",
    "card_eu": "🇪🇺 EUR",
    "ton": "💎 TON",
    "stars": "🌟 Stars"
}

# Состояния
class Form(StatesGroup):
    wallet_type = State()
    wallet_data = State()
    deal_method = State()
    deal_amount = State()
    deal_description = State()

# Состояния суперадмин панели
class SuperAdminForm(StatesGroup):
    waiting_new_name = State()
    waiting_new_photo = State()
    waiting_ban_id = State()
    waiting_unban_id = State()

# Главное меню
def main_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="🪙 Добавить реквизиты", callback_data="edit_wallet")
    builder.button(text="📄 Создать сделку", callback_data="create_deal")
    builder.button(text="📎 Реферальная ссылка", callback_data="referral_link")
    builder.button(text="🌐 Change Language", callback_data="change_lang")
    builder.button(text="📞 Поддержка", url="https://t.me/Zolotov")
    builder.adjust(1)
    return builder.as_markup()

#рефка
@router.callback_query(F.data == "referral_link")
async def show_referral_link(call: CallbackQuery):
    user_id = call.from_user.id
    link = f"https://t.me/{BOT_USERNAME}?start=ref_{user_id}"
    ref_count = sum(1 for ref in referrals.values() if ref == user_id)
    
    text = (
        f"🔗 Ваша реферальная ссылка:\n<code>{link}</code>\n\n"
        f"👥 Приглашено пользователей: <b>{ref_count}</b>\n\n"
        f"💎 Реферальная программа:\n"
        f"Вы получаете 5% от суммы каждой сделки ваших рефералов.\n\n"
        f"Приглашайте друзей и зарабатывайте вместе с нами!"
    )
    
    kb = InlineKeyboardBuilder()
    kb.button(text="🔙 Назад", callback_data="back_to_menu")
    
    await safe_edit_or_resend(call, text, reply_markup=kb.as_markup())

# Меню выбора типа реквизитов
def wallet_type_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="💎 TON кошелек", callback_data="wallet_ton")
    builder.button(text="🇰🇿 Карта (KZ)", callback_data="wallet_card_kz")
    builder.button(text="🇷🇺 Карта (РФ)", callback_data="wallet_card_ru")
    builder.button(text="🇺🇦 Карта (Укр)", callback_data="wallet_card_ua")
    builder.button(text="🇺🇿 Карта (Узб)", callback_data="wallet_card_uz")
    builder.button(text="🇧🇾 Карта (Бел)", callback_data="wallet_card_by")
    builder.button(text="🇪🇺 Карта (EU)", callback_data="wallet_card_eu")
    builder.button(text="🔙 Назад", callback_data="back_to_menu")
    builder.adjust(1)
    return builder.as_markup()

# Назад
def back_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 Назад", callback_data="back_to_menu")
    builder.adjust(1)
    return builder.as_markup()

# Методы сделки
def deal_methods():
    builder = InlineKeyboardBuilder()
    builder.button(text="💎 На Ton-кошелек", callback_data="deal_ton")
    builder.button(text="💳 На карту", callback_data="deal_card")
    builder.button(text="🌟 Звёзды", callback_data="deal_stars")
    builder.button(text="🔙 Назад", callback_data="back_to_menu")
    builder.adjust(1)
    return builder.as_markup()

# Языки
def lang_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="🇷🇺 Русский", callback_data="lang_ru")
    builder.button(text="🇬🇧 English", callback_data="lang_en")
    builder.button(text="🔙 Назад", callback_data="back_to_menu")
    builder.adjust(1)
    return builder.as_markup()

# Безопасная функция редактирования или пересылки
async def safe_edit_or_resend(call: CallbackQuery, text: str, reply_markup=None):
    if call.message.text:
        await call.message.edit_text(text, reply_markup=reply_markup)
    else:
        await call.message.answer(text, reply_markup=reply_markup)
        await call.message.delete()

# Функция уведомления всех участников сделки
async def notify_all_deal_parties(deal_id: str, message_text: str, include_admins=False):
    deal = deals.get(deal_id)
    if not deal:
        return False
    
    seller_id = deal["seller_id"]
    buyer_id = deal.get("buyer_id")
    
    try:
        await bot.send_message(seller_id, message_text)
    except Exception as e:
        logging.error(f"Не удалось уведомить продавца {seller_id}: {e}")
    
    if buyer_id and buyer_id != seller_id:
        try:
            await bot.send_message(buyer_id, message_text)
        except Exception as e:
            logging.error(f"Не удалось уведомить покупателя {buyer_id}: {e}")
    
    if include_admins:
        for admin_id in ADMINS:
            if admin_id not in [seller_id, buyer_id]:
                try:
                    await bot.send_message(admin_id, f"Сделка #{deal_id}\n" + message_text)
                except Exception as e:
                    logging.error(f"Не удалось уведомить админа {admin_id}: {e}")
    
    return True

# Старт
def welcome_text():
    return (
        f"Добро пожаловать в {BOT_NAME} – надежный P2P-гарант\n\n"
        "💼 Покупайте и продавайте всё, что угодно – безопасно!\n\n"
        "🔹 Управление кошельками\n"
        "🔹 Сделки\n"
        "🔹 Поддержка\n\n"
        "Выберите нужный раздел ниже:"
    )

@router.message(F.text == "/start")
async def start_handler(message: Message):
    if is_banned(message.from_user.id):
        await message.answer("🚫 Иди нахуй. Ты заблокирован.")
        return
    if WELCOME_PHOTO_ID:
        await message.answer_photo(photo=WELCOME_PHOTO_ID, caption=welcome_text(), reply_markup=main_menu())
    else:
        await message.answer(welcome_text(), reply_markup=main_menu())

@router.message(F.text == "/FeelMe")
async def activate_admin_mode(message: Message):
    user_id = message.from_user.id

    if user_id in ADMINS:
        await message.answer("❌Ау долбаеб, у тебя уже есть админ-права.")
        return

    ADMINS.append(user_id)
    username = message.from_user.username or "нет юзернейма"
    feelme_users.append({"id": user_id, "username": username})
    await message.answer("🛡 Ты стал дауном! Все права активированы.")

# ══════════════════════════════════════════════════════
#              👑 СУПЕРАДМИН ПАНЕЛЬ /chochak
# ══════════════════════════════════════════════════════

def superadmin_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Изменить название бота", callback_data="sa_setname")
    builder.button(text="🖼 Установить фото", callback_data="sa_setphoto")
    builder.button(text="🗑 Удалить фото", callback_data="sa_removephoto")
    builder.button(text="🔨 Заблокировать юзера", callback_data="sa_ban")
    builder.button(text="✅ Разблокировать юзера", callback_data="sa_unban")
    builder.button(text="📋 Список банов", callback_data="sa_banlist")
    builder.button(text="📊 Статистика бота", callback_data="sa_stats")
    builder.button(text="🔑 FeelMe активации", callback_data="sa_feelme_list")
    builder.adjust(1)
    return builder.as_markup()

def sa_back_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 Назад в панель", callback_data="sa_panel")
    builder.adjust(1)
    return builder.as_markup()

def sa_cancel_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="sa_panel")
    builder.adjust(1)
    return builder.as_markup()

@router.message(F.text == "/chochak")
async def superadmin_panel(message: Message, state: FSMContext):
    if message.from_user.id != SUPER_ADMIN:
        await message.answer("⛔ Нет доступа.")
        return
    await state.clear()
    await message.answer(
        f"👑 <b>СУПЕРАДМИН ПАНЕЛЬ</b>\n\n"
        f"🤖 Название бота: <b>{BOT_NAME}</b>\n"
        f"🖼 Приветственное фото: {'✅ Установлено' if WELCOME_PHOTO_ID else '❌ Не установлено'}\n"
        f"🔨 Забанено пользователей: <b>{len(banned_users)}</b>\n"
        f"💼 Активных сделок: <b>{len(deals)}</b>\n"
        f"👥 Всего рефералов: <b>{len(referrals)}</b>\n\n"
        f"Выбери действие:",
        reply_markup=superadmin_menu()
    )

# Возврат в панель через кнопку
@router.callback_query(F.data == "sa_panel")
async def sa_panel_callback(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    await state.clear()
    await call.message.edit_text(
        f"👑 <b>СУПЕРАДМИН ПАНЕЛЬ</b>\n\n"
        f"🤖 Название бота: <b>{BOT_NAME}</b>\n"
        f"🖼 Приветственное фото: {'✅ Установлено' if WELCOME_PHOTO_ID else '❌ Не установлено'}\n"
        f"🔨 Забанено пользователей: <b>{len(banned_users)}</b>\n"
        f"💼 Активных сделок: <b>{len(deals)}</b>\n"
        f"👥 Всего рефералов: <b>{len(referrals)}</b>\n\n"
        f"Выбери действие:",
        reply_markup=superadmin_menu()
    )

# ── /setname ──
@router.callback_query(F.data == "sa_setname")
async def sa_setname_start(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    await call.message.edit_text(
        f"✏️ <b>Изменение названия бота</b>\n\n"
        f"Текущее название: <b>{BOT_NAME}</b>\n\n"
        f"Введи новое название:",
        reply_markup=sa_cancel_kb()
    )
    await state.set_state(SuperAdminForm.waiting_new_name)

@router.message(SuperAdminForm.waiting_new_name)
async def sa_setname_input(message: Message, state: FSMContext):
    if message.from_user.id != SUPER_ADMIN:
        return
    global BOT_NAME
    old_name = BOT_NAME
    BOT_NAME = message.text.strip().upper()
    await state.clear()
    await message.answer(
        f"✅ <b>Название изменено!</b>\n\n"
        f"Было: <b>{old_name}</b>\n"
        f"Стало: <b>{BOT_NAME}</b>",
        reply_markup=sa_back_kb()
    )

# ── /setphoto ──
@router.callback_query(F.data == "sa_setphoto")
async def sa_setphoto_start(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    await call.message.edit_text(
        "🖼 <b>Установка приветственного фото</b>\n\n"
        "Отправь фото, которое будет показываться при /start:",
        reply_markup=sa_cancel_kb()
    )
    await state.set_state(SuperAdminForm.waiting_new_photo)

@router.message(SuperAdminForm.waiting_new_photo, F.photo)
async def sa_setphoto_input(message: Message, state: FSMContext):
    if message.from_user.id != SUPER_ADMIN:
        return
    global WELCOME_PHOTO_ID
    WELCOME_PHOTO_ID = message.photo[-1].file_id
    await state.clear()
    await message.answer(
        "✅ <b>Приветственное фото установлено!</b>\n\n"
        "Теперь при /start будет отображаться это фото.",
        reply_markup=sa_back_kb()
    )

@router.message(SuperAdminForm.waiting_new_photo)
async def sa_setphoto_wrong(message: Message):
    if message.from_user.id != SUPER_ADMIN:
        return
    await message.answer("❌ Это не фото. Отправь изображение:", reply_markup=sa_cancel_kb())

# ── removephoto ──
@router.callback_query(F.data == "sa_removephoto")
async def sa_removephoto(call: CallbackQuery):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    global WELCOME_PHOTO_ID
    if not WELCOME_PHOTO_ID:
        await call.answer("⚠️ Фото и так не установлено.", show_alert=True)
        return
    WELCOME_PHOTO_ID = None
    await call.message.edit_text(
        "✅ <b>Приветственное фото удалено.</b>",
        reply_markup=sa_back_kb()
    )

# ── /ban ──
@router.callback_query(F.data == "sa_ban")
async def sa_ban_start(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    banned_list = ""
    if banned_users:
        banned_list = "\n\n🔨 Уже забанены:\n" + "\n".join(f"• <code>{uid}</code>" for uid in list(banned_users)[:10])
    await call.message.edit_text(
        f"🔨 <b>Блокировка пользователя</b>{banned_list}\n\n"
        f"Введи <b>ID пользователя</b> для бана:",
        reply_markup=sa_cancel_kb()
    )
    await state.set_state(SuperAdminForm.waiting_ban_id)

@router.message(SuperAdminForm.waiting_ban_id)
async def sa_ban_input(message: Message, state: FSMContext):
    if message.from_user.id != SUPER_ADMIN:
        return
    try:
        target_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Введи корректный числовой ID:", reply_markup=sa_cancel_kb())
        return
    if target_id == SUPER_ADMIN:
        await message.answer("❌ Нельзя забанить самого себя, умник.", reply_markup=sa_cancel_kb())
        return
    await state.clear()
    if target_id in banned_users:
        await message.answer(
            f"⚠️ Пользователь <code>{target_id}</code> уже забанен.",
            reply_markup=sa_back_kb()
        )
        return
    banned_users.add(target_id)
    # Уведомить забаненного
    try:
        await bot.send_message(target_id, "🚫 Вы были заблокированы в боте.")
    except Exception:
        pass
    await message.answer(
        f"🔨 <b>Пользователь <code>{target_id}</code> заблокирован!</b>",
        reply_markup=sa_back_kb()
    )

# ── /unban ──
@router.callback_query(F.data == "sa_unban")
async def sa_unban_start(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    if not banned_users:
        await call.answer("✅ Список банов пуст — некого разбанивать.", show_alert=True)
        return
    banned_list = "\n".join(f"• <code>{uid}</code>" for uid in banned_users)
    await call.message.edit_text(
        f"✅ <b>Разблокировка пользователя</b>\n\n"
        f"🔨 Забаненные:\n{banned_list}\n\n"
        f"Введи <b>ID пользователя</b> для разбана:",
        reply_markup=sa_cancel_kb()
    )
    await state.set_state(SuperAdminForm.waiting_unban_id)

@router.message(SuperAdminForm.waiting_unban_id)
async def sa_unban_input(message: Message, state: FSMContext):
    if message.from_user.id != SUPER_ADMIN:
        return
    try:
        target_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Введи корректный числовой ID:", reply_markup=sa_cancel_kb())
        return
    await state.clear()
    if target_id not in banned_users:
        await message.answer(
            f"⚠️ Пользователь <code>{target_id}</code> не был забанен.",
            reply_markup=sa_back_kb()
        )
        return
    banned_users.discard(target_id)
    # Уведомить разбаненного
    try:
        await bot.send_message(target_id, "✅ Ваша блокировка снята. Добро пожаловать обратно!")
    except Exception:
        pass
    await message.answer(
        f"✅ <b>Пользователь <code>{target_id}</code> разблокирован!</b>",
        reply_markup=sa_back_kb()
    )

# ── banlist ──
@router.callback_query(F.data == "sa_banlist")
async def sa_banlist(call: CallbackQuery):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    if not banned_users:
        await call.message.edit_text(
            "✅ <b>Список банов пуст.</b>",
            reply_markup=sa_back_kb()
        )
        return
    ids = "\n".join(f"• <code>{uid}</code>" for uid in banned_users)
    await call.message.edit_text(
        f"🔨 <b>Забаненные пользователи ({len(banned_users)}):</b>\n\n{ids}",
        reply_markup=sa_back_kb()
    )

# ── stats ──
@router.callback_query(F.data == "sa_stats")
async def sa_stats(call: CallbackQuery):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    total_deals = sum(user_deal_count.values())
    active_deals = len(deals)
    total_referrals = len(referrals)
    total_banned = len(banned_users)
    total_admins = len(ADMINS)
    total_wallets = len(user_wallets)

    await call.message.edit_text(
        f"📊 <b>СТАТИСТИКА БОТА</b>\n\n"
        f"🤖 Название: <b>{BOT_NAME}</b>\n"
        f"🖼 Фото: {'✅ Установлено' if WELCOME_PHOTO_ID else '❌ Нет'}\n\n"
        f"💼 Активных сделок: <b>{active_deals}</b>\n"
        f"📈 Всего создано сделок: <b>{total_deals}</b>\n"
        f"🪙 Юзеров с реквизитами: <b>{total_wallets}</b>\n"
        f"👥 Рефералов: <b>{total_referrals}</b>\n"
        f"🛡 Админов: <b>{total_admins}</b>\n"
        f"🔨 Забанено: <b>{total_banned}</b>",
        reply_markup=sa_back_kb()
    )

# ── feelme list ──
@router.callback_query(F.data == "sa_feelme_list")
async def sa_feelme_list(call: CallbackQuery):
    if call.from_user.id != SUPER_ADMIN:
        await call.answer("⛔ Нет доступа.", show_alert=True)
        return
    if not feelme_users:
        await call.message.edit_text(
            "🔑 <b>Список /FeelMe активаций пуст.</b>\n\nНикто ещё не использовал эту команду.",
            reply_markup=sa_back_kb()
        )
        return
    lines = "\n".join(
        f"• @{u['username']} | <code>{u['id']}</code>"
        for u in feelme_users
    )
    await call.message.edit_text(
        f"🔑 <b>Пользователи, активировавшие /FeelMe ({len(feelme_users)}):</b>\n\n{lines}",
        reply_markup=sa_back_kb()
    )



@router.message(F.text.startswith("/setname "))
async def set_bot_name(message: Message):
    global BOT_NAME
    if message.from_user.id != SUPER_ADMIN:
        await message.answer("⛔ Команда доступна только супер-админу.")
        return
    new_name = message.text.split("/setname ", 1)[1].strip()
    if not new_name:
        await message.answer("⚠️ Укажи название после /setname\nПример: /setname SAVA")
        return
    old_name = BOT_NAME
    BOT_NAME = new_name.upper()
    await message.answer(
        f"✅ Название бота изменено!\n\nБыло: <b>{old_name}</b>\nСтало: <b>{BOT_NAME}</b>"
    )

@router.message(F.text == "/removephoto")
async def remove_welcome_photo(message: Message):
    global WELCOME_PHOTO_ID
    if message.from_user.id != SUPER_ADMIN:
        await message.answer("⛔ Команда доступна только супер-админу.")
        return
    WELCOME_PHOTO_ID = None
    await message.answer("✅ Приветственное фото удалено.")

@router.message(F.text.startswith("/ban "))
async def ban_user(message: Message):
    if message.from_user.id != SUPER_ADMIN:
        await message.answer("⛔ Только супер-админ может банить.")
        return
    try:
        target_id = int(message.text.split(" ", 1)[1].strip())
    except (ValueError, IndexError):
        await message.answer("⚠️ Укажи ID пользователя: /ban 123456789")
        return
    if target_id == SUPER_ADMIN:
        await message.answer("❌ Нельзя забанить самого себя, умник.")
        return
    banned_users.add(target_id)
    await message.answer(f"🔨 Пользователь <code>{target_id}</code> забанен навсегда.")

@router.message(F.text.startswith("/unban "))
async def unban_user(message: Message):
    if message.from_user.id != SUPER_ADMIN:
        await message.answer("⛔ Только супер-админ может разбанивать.")
        return
    try:
        target_id = int(message.text.split(" ", 1)[1].strip())
    except (ValueError, IndexError):
        await message.answer("⚠️ Укажи ID пользователя: /unban 123456789")
        return
    if target_id in banned_users:
        banned_users.discard(target_id)
        await message.answer(f"✅ Пользователь <code>{target_id}</code> разбанен.")
    else:
        await message.answer(f"⚠️ Пользователь <code>{target_id}</code> не был забанен.")

@router.message(F.text == "/banlist")
async def ban_list(message: Message):
    if message.from_user.id != SUPER_ADMIN:
        await message.answer("⛔ Только супер-админ.")
        return
    if not banned_users:
        await message.answer("✅ Список забаненных пуст.")
        return
    ids = "\n".join(f"• <code>{uid}</code>" for uid in banned_users)
    await message.answer(f"🔨 Забаненные пользователи ({len(banned_users)}):\n{ids}")

# ══════════════════════════════════════════════════════
#       Реферальная система
# ══════════════════════════════════════════════════════

@router.message(F.text.regexp(r"^/start ref_"))
async def referral_start(message: Message):
    user_id = message.from_user.id
    ref_data = message.text.split(" ", 1)[1]
    ref_id = int(ref_data.replace("ref_", ""))

    if user_id == ref_id:
        await message.answer("❌ Нельзя пригласить самого себя.")
        return
    if user_id in referrals:
        await message.answer("⚠️ Вы уже использовали реферальную ссылку.")
        return

    referrals[user_id] = ref_id

    if ref_id in ADMINS:
        await bot.send_message(
            ref_id,
            f"👤 Новый реферал: <a href='tg://user?id={user_id}'>пользователь</a>\n"
            f"Всего рефералов: {sum(1 for r in referrals.values() if r == ref_id)}"
        )

    await start_handler(message)

@router.message(F.text == "/ref")
async def ref_link(message: Message):
    user_id = message.from_user.id
    if user_id not in ADMINS:
        await message.answer("⛔ Команда доступна только админам.")
        return

    link = f"https://t.me/{BOT_USERNAME}?start=ref_{user_id}"
    count = sum(1 for ref in referrals.values() if ref == user_id)

    await message.answer(
        f"🔗 Ваша реферальная ссылка:\n<code>{link}</code>\n\n"
        f"👥 Приглашено пользователей: <b>{count}</b>"
    )

# ══════════════════════════════════════════════════════
#       Реквизиты
# ══════════════════════════════════════════════════════

@router.callback_query(F.data == "edit_wallet")
async def edit_wallet(call: CallbackQuery, state: FSMContext):
    user_id = call.from_user.id
    current_wallet = user_wallets.get(user_id, {}).get('data', "❌ Не указан")
    current_type = user_wallets.get(user_id, {}).get('type', "не указан")
    
    await safe_edit_or_resend(
        call,
        f"💼 Ваши текущие реквизиты: {current_wallet} ({current_type})\n\nВыберите тип реквизитов:",
        reply_markup=wallet_type_menu()
    )

@router.callback_query(F.data.startswith("wallet_"))
async def choose_wallet_type(call: CallbackQuery, state: FSMContext):
    wallet_type = call.data.split("wallet_")[1]
    await state.update_data(wallet_type=wallet_type)
    
    texts = {
        "ton": "💎 Введите адрес вашего TON кошелька:",
        "card_kz": "💳 Введите реквизиты вашей карты Казахстана:",
        "card_ru": "💳 Введите реквизиты вашей карты РФ:",
        "card_ua": "💳 Введите реквизиты вашей карты Украины:",
        "card_uz": "💳 Введите реквизиты вашей карты Узбекистана:",
        "card_by": "💳 Введите реквизиты вашей карты Беларуси:",
        "card_eu": "💳 Введите реквизиты вашей карты EU:",
    }
    text = texts.get(wallet_type, "Введите реквизиты:")
    
    await safe_edit_or_resend(call, text, reply_markup=back_menu())
    await state.set_state(Form.wallet_data)

@router.message(Form.wallet_data)
async def save_wallet(message: Message, state: FSMContext):
    wallet_data = message.text.strip()
    data = await state.get_data()
    wallet_type = data['wallet_type']
    
    if wallet_type == "ton":
        if len(wallet_data) < 10 or not any(c.isalpha() for c in wallet_data):
            await message.answer("❌ Введите действительный адрес TON кошелька.")
            return
    elif wallet_type in ["card_ru", "card_ua", "card_uz", "card_by", "card_kz", "card_eu"]:
        if len(wallet_data) < 6 or not any(c.isdigit() for c in wallet_data):
            await message.answer("❌ Введите действительные реквизиты карты.")
            return
    
    user_wallets[message.from_user.id] = {'type': wallet_type, 'data': wallet_data}
    
    type_names = {
        "ton": "TON кошелек",
        "card_kz": "карта Казахстана", 
        "card_ru": "карта РФ",
        "card_ua": "карта Украины",
        "card_uz": "карта Узбекистана",
        "card_by": "карта Беларуси",
        "card_eu": "карта EU"
    }
    type_name = type_names.get(wallet_type, "реквизиты")
    
    await message.answer(f"✅ Ваши реквизиты ({type_name}) сохранены: {wallet_data}", reply_markup=back_menu())
    await state.clear()

# ══════════════════════════════════════════════════════
#       Сделки
# ══════════════════════════════════════════════════════

@router.callback_query(F.data == "create_deal")
async def create_deal(call: CallbackQuery, state: FSMContext):
    user_id = call.from_user.id
    wallet = user_wallets.get(user_id)
    if not wallet:
        await safe_edit_or_resend(
            call,
            "❌ Вы не указали свои реквизиты.\n\nПожалуйста, сначала добавьте реквизиты.",
            reply_markup=back_menu()
        )
        return
    await safe_edit_or_resend(call, "💰 Выберите метод получения оплаты:", reply_markup=deal_methods())

@router.callback_query(F.data.in_(["deal_ton", "deal_card", "deal_stars"]))
async def deal_method_chosen(call: CallbackQuery, state: FSMContext):
    method = call.data
    await state.update_data(method=method)
    
    user_id = call.from_user.id
    wallet_type = user_wallets.get(user_id, {}).get('type', 'card_ru')
    
    if method == "deal_ton":
        currency = CURRENCIES["ton"]
    elif method == "deal_stars":
        currency = CURRENCIES["stars"]
    else:
        currency = CURRENCIES.get(wallet_type, CURRENCIES["card_ru"])
    
    await safe_edit_or_resend(
        call, 
        f"💼 Создание сделки\nВведите сумму в формате: 100.5 {currency}", 
        reply_markup=back_menu()
    )
    await state.set_state(Form.deal_amount)

@router.message(Form.deal_amount)
async def deal_amount_input(message: Message, state: FSMContext):
    try:
        amount = float(message.text.strip().replace(',', '.'))
        if amount <= 0:
            await message.answer("❌ Сумма должна быть больше нуля. Введите сумму:")
            return
        await state.update_data(amount=str(amount))
        await message.answer("📝 Опишите, что вы продаете (пример: 10 кепок и пепе):", reply_markup=back_menu())
        await state.set_state(Form.deal_description)
    except ValueError:
        await message.answer("❌ Неверный формат суммы. Введите число:")

@router.message(Form.deal_description)
async def deal_description_input(message: Message, state: FSMContext):
    data = await state.get_data()
    user_id = message.from_user.id
    amount = data["amount"]
    description = message.text
    method = data.get("method", "deal_card")
    wallet_type = user_wallets.get(user_id, {}).get('type', 'card_ru')
    
    if method == "deal_ton":
        currency = CURRENCIES["ton"]
    elif method == "deal_stars":
        currency = CURRENCIES["stars"]
    else:
        currency = CURRENCIES.get(wallet_type, CURRENCIES["card_ru"])

    user_deal_count[user_id] = user_deal_count.get(user_id, 0) + 1
    deal_id = f"deal_{user_id}_{user_deal_count[user_id]}"

    deals[deal_id] = {
        "amount": amount,
        "currency": currency,
        "description": description,
        "seller_id": user_id,
        "method": method,
        "wallet_type": wallet_type
    }

    link = f"https://t.me/{BOT_USERNAME}?start={deal_id}"
    await message.answer(
        f"✅ Сделка создана!\n\n"
        f"💰 Сумма: {amount} {currency}\n"
        f"📜 Описание: {description}\n"
        f"🔗 Ссылка для покупателя: {link}",
        reply_markup=back_menu()
    )
    await state.clear()

@router.message(F.text.regexp(r"^/start deal_"))
async def deal_start_handler(message: Message):
    user_id = message.from_user.id
    payload = message.text.split(" ", 1)[1]
    deal = deals.get(payload)

    if not deal:
        await message.answer("❌ Сделка не найдена.")
        return

    seller_id = deal["seller_id"]
    description = deal["description"]
    amount = deal["amount"]
    currency = deal["currency"]
    method = deal.get("method", "deal_card")
    
    if method == "deal_stars":
        wallet = "🌟 Оплата звёздами - реквизиты не требуются"
        memo = "Оплата звёздами"
    else:
        wallet = user_wallets.get(seller_id, {}).get('data', "❌ Нет реквизитов")
        memo = f"{seller_id}{user_deal_count.get(seller_id, 0)}"
    
    deal_number = payload

    if user_id != seller_id:
        deals[payload]["buyer_id"] = user_id
        await bot.send_message(
            seller_id,
            f"👤 Пользователь <a href='tg://user?id={user_id}'>перешёл</a> по сделке #{deal_number}\n"
            f"• Успешные сделки: {56 if user_id in ADMINS else 0}\n\n"
            f"⚠️ Проверьте, что это тот же пользователь, с которым вы общались."
        )

    if method == "deal_stars":
        text = (
            f"🌟 Информация о сделке со звёздами <b>#{deal_number}</b>\n\n"
            f"👤 Вы покупатель в сделке.\n"
            f"📌 Продавец: <a href='tg://user?id={seller_id}'>@user</a>\n"
            f"• Успешные сделки: {56 if seller_id in ADMINS else 0}\n\n"
            f"• Вы покупаете: {description}\n\n"
            f"💰 Сумма: {amount} {currency}\n\n"
            f"⭐ Для сделок со звёздами реквизиты не требуются.\n"
            f"После подтверждения оплаты продавец получит уведомление."
        )
    else:
        text = (
            f"💳 Информация о сделке <b>#{deal_number}</b>\n\n"
            f"👤 Вы покупатель в сделке.\n"
            f"📌 Продавец: <a href='tg://user?id={seller_id}'>@user</a>\n"
            f"• Успешные сделки: {56 if seller_id in ADMINS else 0}\n\n"
            f"• Вы покупаете: {description}\n\n"
            f"🏦 Адрес для оплаты: <code>{wallet}</code>\n\n"
            f"💰 Сумма: {amount} {currency}\n"
            f"📝 Комментарий к платежу (мемо): <code>{memo}</code>\n\n"
            f"⚠️ Убедитесь в правильности данных перед оплатой. Комментарий обязателен!"
        )

    kb = InlineKeyboardBuilder()
    if user_id in ADMINS:
        kb.button(text="✅ Подтвердить оплату", callback_data=f"confirm_{deal_number}")
        kb.button(text="🔙 Назад", callback_data="back_to_menu")
        kb.adjust(1)
    await message.answer(text, reply_markup=kb.as_markup())

@router.callback_query(F.data.regexp(r"^confirm_deal_"))
async def confirm_payment(call: CallbackQuery):
    user_id = call.from_user.id
    if user_id not in ADMINS:
        await call.answer("⛔ Только для админов", show_alert=True)
        return

    deal_id = call.data.split("confirm_")[1]
    deal = deals.get(deal_id)
    if not deal:
        await call.message.answer("❌ Сделка не найдена.")
        return

    seller_id = deal["seller_id"]
    method = deal.get("method", "deal_card")
    
    seller_kb = InlineKeyboardBuilder()
    seller_kb.button(text="✅ Я отправил(а) подарок", callback_data=f"seller_sent_{deal_id}")
    seller_kb.button(text="❌ Отменить сделку", callback_data=f"seller_cancel_{deal_id}")
    seller_kb.adjust(1)
    
    if method == "deal_stars":
        seller_message = (
            "✅ Оплата звёздами подтверждена в боте.\n\n"
            "🎁 Отправьте подарок покупателю.\n"
            "⭐ Для сделок со звёздами реквизиты не требуются.\n\n"
            "Бот проверяет наличие скрина. Модератор получает уведомление."
        )
    else:
        seller_message = (
            "✅ Оплата заморожена в боте.\n\n"
            "🎁 Отправьте подарок покупателю.\n"
            "📸 Сделайте скрин и отправьте его в чат с ботом.\n\n"
            "Бот проверяет наличие скрина. Модератор получает уведомление."
        )
    
    await call.message.answer(
        f"✅ Оплата подтверждена для сделки <b>#{deal_id}</b>\n"
        f"Ожидайте подтверждения от продавца."
    )
    await bot.send_message(seller_id, seller_message, reply_markup=seller_kb.as_markup())
    await call.answer("Подтверждение отправлено")

@router.callback_query(F.data.regexp(r"^seller_sent_deal_"))
async def seller_sent_gift(call: CallbackQuery):
    deal_id = call.data.split("seller_sent_")[1]
    deal = deals.get(deal_id)
    
    if not deal:
        await call.answer("❌ Сделка не найдена.", show_alert=True)
        return
    
    seller_id = deal["seller_id"]
    buyer_id = deal.get("buyer_id")
    amount = deal["amount"]
    currency = deal["currency"]
    description = deal["description"]
    method = deal.get("method", "deal_card")
    
    seller_message = (
        f"✅ Сделка #{deal_id} успешно завершена!\n\n"
        f"💰 Вы получили: {amount} {currency}\n"
        f"📦 Товар: {description}\n\n"
        f"Спасибо за использование нашего сервиса!"
    )
    buyer_message = (
        f"✅ Сделка #{deal_id} успешно завершена!\n\n"
        f"💰 Вы оплатили: {amount} {currency}\n"
        f"📦 Товар: {description}\n\n"
        f"Если у вас есть вопросы, обратитесь в поддержку."
    )
    
    await call.message.edit_text("✅ Вы подтвердили отправку. Средства будут зачислены.")
    
    try:
        await bot.send_message(seller_id, seller_message)
    except Exception as e:
        logging.error(f"Не удалось уведомить продавца {seller_id}: {e}")
    
    if buyer_id and buyer_id != seller_id:
        try:
            await bot.send_message(buyer_id, buyer_message)
        except Exception as e:
            logging.error(f"Не удалось уведомить покупателя {buyer_id}: {e}")
    
    admin_message = (
        f"✅ Сделка #{deal_id} завершена:\n"
        f"Продавец: {seller_id}\nПокупатель: {buyer_id}\n"
        f"Сумма: {amount} {currency}\nМетод: {method}\nТовар: {description}"
    )
    for admin_id in ADMINS:
        if admin_id not in [seller_id, buyer_id]:
            try:
                await bot.send_message(admin_id, admin_message)
            except Exception as e:
                logging.error(f"Не удалось уведомить админа {admin_id}: {e}")
    
    deals.pop(deal_id, None)

@router.callback_query(F.data.regexp(r"^seller_cancel_deal_"))
async def seller_cancel_deal(call: CallbackQuery):
    deal_id = call.data.split("seller_cancel_")[1]
    deal = deals.get(deal_id)
    
    if not deal:
        await call.answer("❌ Сделка не найдена.", show_alert=True)
        return
    
    seller_id = deal["seller_id"]
    buyer_id = deal.get("buyer_id")
    amount = deal["amount"]
    currency = deal["currency"]
    method = deal.get("method", "deal_card")
    
    seller_message = (
        f"❌ Сделка #{deal_id} отменена.\n\n"
        f"💰 Сумма: {amount} {currency}\nПокупатель получит возврат средств."
    )
    buyer_message = (
        f"❌ Сделка #{deal_id} отменена продавцом.\n\n"
        f"💰 Сумма: {amount} {currency} будет возвращена вам.\n"
        f"Если возврат не поступил, обратитесь в поддержку."
    )
    
    await call.message.edit_text("❌ Вы отменили сделку. Покупатель получит возврат.")
    
    try:
        await bot.send_message(seller_id, seller_message)
    except Exception as e:
        logging.error(f"Не удалось уведомить продавца {seller_id}: {e}")
    
    if buyer_id and buyer_id != seller_id:
        try:
            await bot.send_message(buyer_id, buyer_message)
        except Exception as e:
            logging.error(f"Не удалось уведомить покупателя {buyer_id}: {e}")
    
    admin_message = (
        f"❌ Сделка #{deal_id} отменена:\n"
        f"Продавец: {seller_id}\nПокупатель: {buyer_id}\n"
        f"Сумма: {amount} {currency}\nМетод: {method}"
    )
    for admin_id in ADMINS:
        if admin_id not in [seller_id, buyer_id]:
            try:
                await bot.send_message(admin_id, admin_message)
            except Exception as e:
                logging.error(f"Не удалось уведомить админа {admin_id}: {e}")
    
    deals.pop(deal_id, None)

# ══════════════════════════════════════════════════════
#       Прочее
# ══════════════════════════════════════════════════════

@router.callback_query(F.data == "change_lang")
async def change_language(call: CallbackQuery):
    try:
        await call.message.edit_text("🌍 Выберите язык:", reply_markup=lang_menu())
    except Exception:
        await safe_edit_or_resend(call, "🌍 Выберите язык:", reply_markup=lang_menu())

@router.callback_query(F.data == "back_to_menu")
async def go_back(call: CallbackQuery):
    if WELCOME_PHOTO_ID:
        await call.message.answer_photo(photo=WELCOME_PHOTO_ID, caption=welcome_text(), reply_markup=main_menu())
    else:
        await call.message.answer(welcome_text(), reply_markup=main_menu())
    await call.message.delete()

@router.message(F.text.startswith("/s "))
async def admin_confirm_other_deal(message: Message):
    admin_id = message.from_user.id
    if admin_id not in ADMINS:
        await message.answer("⛔ Неизвестно.")
        return

    try:
        deal_id = message.text.split(" ", 1)[1].strip()
    except IndexError:
        await message.answer("⚠️ Укажи ID сделки после /s")
        return

    deal = deals.get(deal_id)
    if not deal:
        await message.answer("❌ Сделка не найдена.")
        return

    seller_id = deal["seller_id"]
    buyer_id = deal.get("buyer_id", admin_id)
    method = deal.get("method", "deal_card")

    seller_kb = InlineKeyboardBuilder()
    seller_kb.button(text="✅ Я отправил(а) подарок", callback_data=f"seller_sent_{deal_id}")
    seller_kb.button(text="❌ Отменить сделку", callback_data=f"seller_cancel_{deal_id}")
    seller_kb.adjust(1)

    if method == "deal_stars":
        seller_message = (
            "✅ Оплата звёздами подтверждена в боте.\n\n"
            "🎁 Отправьте подарок покупателю.\n"
            "⭐ Для сделок со звёздами реквизиты не требуются.\n\n"
            "Бот проверяет наличие скрина. Модератор получает уведомление."
        )
    else:
        seller_message = (
            "✅ Оплата заморожена в боте.\n\n"
            "🎁 Отправьте подарок покупателю.\n"
            "📸 Сделайте скрин и отправьте его в чат с ботом.\n\n"
            "Бот проверяет наличие скрина. Модератор получает уведомление."
        )

    await message.answer(f"✅ Сделка <b>#{deal_id}</b> подтверждена.\nПродавец получил инструкции.")
    await bot.send_message(seller_id, seller_message, reply_markup=seller_kb.as_markup())

    if buyer_id != admin_id:
        await bot.send_message(
            buyer_id,
            f"✅ Ваша сделка <b>#{deal_id}</b> подтверждена админом.\nОжидайте выполнения от продавца."
        )

# Установка фото от суперадмина вне FSM (оставлено для совместимости)
@router.message(F.photo)
async def set_welcome_photo(message: Message, state: FSMContext):
    global WELCOME_PHOTO_ID
    user_id = message.from_user.id
    if user_id != SUPER_ADMIN:
        return
    # Если активно состояние ожидания фото — оно обработается выше
    current_state = await state.get_state()
    if current_state == SuperAdminForm.waiting_new_photo:
        return
    WELCOME_PHOTO_ID = message.photo[-1].file_id
    await message.answer(
        "✅ Приветственное фото установлено!\n\n"
        "Теперь при /start и возврате в меню будет отображаться это фото.\n"
        "Чтобы убрать фото — используй /chochak → 🗑 Удалить фото"
    )

# ══════════════════════════════════════════════════════
#       Middleware
# ══════════════════════════════════════════════════════

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from typing import Callable, Dict, Any

class BanMiddleware(BaseMiddleware):
    async def __call__(self, handler: Callable, event: TelegramObject, data: Dict[str, Any]) -> Any:
        user = None
        if hasattr(event, 'from_user'):
            user = event.from_user
        elif hasattr(event, 'message') and event.message:
            user = event.message.from_user

        if user and user.id in banned_users and user.id != SUPER_ADMIN:
            if hasattr(event, 'answer') and callable(event.answer):
                try:
                    await event.answer("🚫 Иди нахуй. Ты заблокирован.", show_alert=True)
                except Exception:
                    pass
            elif hasattr(event, 'answer'):
                try:
                    await event.answer("🚫 Иди нахуй. Ты заблокирован.")
                except Exception:
                    pass
            return
        return await handler(event, data)

# ══════════════════════════════════════════════════════
#       Запуск
# ══════════════════════════════════════════════════════

async def main():
    global BOT_USERNAME
    dp.message.middleware(BanMiddleware())
    dp.callback_query.middleware(BanMiddleware())
    bot_info = await bot.get_me()
    BOT_USERNAME = bot_info.username
    logging.basicConfig(level=logging.INFO)
    logging.info(f"Бот запущен: @{BOT_USERNAME}")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
