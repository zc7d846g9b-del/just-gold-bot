import asyncio
import json
import logging
import os
import time
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- НАЛАШТУВАННЯ ---
TOKEN = "9023564716:AAE-hiftR-hpYNKEyJXKjAmJO375P2OI7IY"
CARD_NUMBER = "4323 3473 6231 2867"
CARD_RAW = "4323347362312867"
ADMIN_ID = 6192175811
SUPPORT_URL = "https://t.me/Terax_Garant"
REVIEWS_URL = "https://t.me/LedsInfo"
DB_FILE = "db.json"

GOLD_PACKS = {
    "pack_100":  {"gold": 100,  "label": "🥉 100 G"},
    "pack_500":  {"gold": 500,  "label": "🥈 500 G"},
    "pack_1000": {"gold": 1000, "label": "🥇 1000 G"},
    "pack_2500": {"gold": 2500, "label": "💎 2500 G"},
    "pack_5000": {"gold": 5000, "label": "👑 5000 G"},
}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# --- БАЗА ДАНИХ (JSON) ---
def load_db() -> dict:
    if not os.path.exists(DB_FILE):
        return {"gold_price": 0.65, "users": {}, "orders": {}}
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            data.setdefault("gold_price", 0.65)
            data.setdefault("users", {})
            data.setdefault("orders", {})
            return data
    except Exception:
        return {"gold_price": 0.65, "users": {}, "orders": {}}

def save_db(data: dict) -> None:
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

db = load_db()

def get_price() -> float:
    return float(db.get("gold_price", 0.65))

def get_user(user_id: int, username: str | None = None) -> dict:
    uid = str(user_id)
    users = db["users"]
    if uid not in users:
        users[uid] = {
            "username": username or "Без ніку",
            "balance_uah": 0.0,
            "balance_gold": 0.0,
            "deals": 0,
            "banned": False,
        }
        save_db(db)
    elif username:
        users[uid]["username"] = username
    return users[uid]

def is_banned(user_id: int) -> bool:
    if user_id == ADMIN_ID:
        return False
    return bool(db["users"].get(str(user_id), {}).get("banned", False))

def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

# --- СТАНИ FSM ---
class PaymentState(StatesGroup):
    waiting_for_receipt = State()

class AdminState(StatesGroup):
    ban_user = State()
    unban_user = State()
    give_gold_id = State()
    give_gold_amount = State()
    take_gold_id = State()
    take_gold_amount = State()
    broadcast = State()
    set_price = State()

# --- КЛАВІАТУРИ ---
def main_menu_kb(user_id: int):
    kb = InlineKeyboardBuilder()
    kb.button(text="💰 Купити голду", callback_data="buy_gold")
    kb.button(text="📤 Продати голду", callback_data="sell_gold")
    kb.button(text="👤 Профіль", callback_data="profile")
    kb.button(text="📊 Курс", callback_data="rate")
    kb.button(text="⭐️ Відгуки", url=REVIEWS_URL)
    kb.button(text="🛡 Підтримка", url=SUPPORT_URL)
    if user_id == ADMIN_ID:
        kb.button(text="🛠 Адмін-панель", callback_data="admin_panel")
        kb.adjust(2, 2, 2, 1)
    else:
        kb.adjust(2, 2, 2)
    return kb.as_markup()

def admin_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="🚫 Забанити", callback_data="adm_ban")
    kb.button(text="✅ Розбанити", callback_data="adm_unban")
    kb.button(text="🪙 Видати голду", callback_data="adm_give_gold")
    kb.button(text="➖ Забрати голду", callback_data="adm_take_gold")
    kb.button(text="💸 Змінити курс", callback_data="adm_set_price")
    kb.button(text="📣 Розсилка всім", callback_data="adm_broadcast")
    kb.button(text="📊 Статистика", callback_data="adm_stats")
    kb.button(text="◀️ В меню", callback_data="main_menu")
    kb.adjust(2, 2, 2, 2)
    return kb.as_markup()

def order_review_kb(order_id: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Підтвердити", callback_data=f"ord_ok_{order_id}")
    kb.button(text="❌ Відхилити", callback_data=f"ord_no_{order_id}")
    kb.adjust(2)
    return kb.as_markup()

def packs_kb():
    price_per_g = get_price()
    kb = InlineKeyboardBuilder()
    for pack_id, info in GOLD_PACKS.items():
        price = round(info["gold"] * price_per_g, 2)
        kb.button(
            text=f"{info['label']} — {price} грн",
            callback_data=f"select_{pack_id}"
        )
    kb.button(text="◀️ Назад в меню", callback_data="main_menu")
    kb.adjust(1)
    return kb.as_markup()

def back_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="◀️ Назад в меню", callback_data="main_menu")
    return kb.as_markup()

def admin_cancel_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="◀️ В адмін-панель", callback_data="admin_panel")
    return kb.as_markup()

def cancel_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Скасувати", callback_data="main_menu")
    return kb.as_markup()

# --- ПЕРЕВІРКА БАНУ ---
@dp.message.outer_middleware()
async def ban_message_middleware(handler, event, data):
    if isinstance(event, types.Message) and event.from_user and is_banned(event.from_user.id):
        await event.answer("🚫 Ви заблоковані в боті **JUST GOLD**.", parse_mode="Markdown")
        return
    return await handler(event, data)

@dp.callback_query.outer_middleware()
async def ban_callback_middleware(handler, event, data):
    if isinstance(event, types.CallbackQuery) and event.from_user and is_banned(event.from_user.id):
        await event.answer("🚫 Ви заблоковані в боті JUST GOLD.", show_alert=True)
        return
    return await handler(event, data)

# --- КОРИСТУВАЦЬКІ ОБРОБНИКИ ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    get_user(message.from_user.id, message.from_user.username)
    save_db(db)
    price = get_price()
    text = (
        "👋 **Ласкаво просимо до JUST GOLD!**\n\n"
        "Тут ти можеш швидко та безпечно купити або продати голду за найкращим курсом.\n\n"
        f"💸 **Актуальний курс:** `1G = {price} грн`\n"
        "Оберіть потрібний розділ нижче 👇"
    )
    await message.answer(text, reply_markup=main_menu_kb(message.from_user.id), parse_mode="Markdown")

@dp.callback_query(F.data == "main_menu")
async def cb_main_menu(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    price = get_price()
    text = (
        "🏠 **Головне меню JUST GOLD**\n\n"
        f"💸 **Актуальний курс:** `1G = {price} грн`\n"
        "Оберіть дію:"
    )
    await callback.message.edit_text(text, reply_markup=main_menu_kb(callback.from_user.id), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "profile")
async def cb_profile(callback: types.CallbackQuery):
    user = get_user(callback.from_user.id, callback.from_user.username)
    text = (
        "👤 **Твій профіль**\n\n"
        f"🆔 ID: `{callback.from_user.id}`\n"
        f"💵 Баланс: `{user['balance_uah']} грн`\n"
        f"🪙 Голда: `{user['balance_gold']} G`\n"
        f"🤝 Угод: `{user['deals']}`"
    )
    await callback.message.edit_text(text, reply_markup=back_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "rate")
async def cb_rate(callback: types.CallbackQuery):
    price = get_price()
    sell_price = round(price * 0.85, 2)
    text = (
        "📊 **Актуальний курс JUST GOLD**\n\n"
        f"• Купівля у нас: **1G = {price} грн**\n"
        f"• Продаж нам: **1G = {sell_price} грн**\n\n"
        "💡 *Оплата приймається на банківську картку.*"
    )
    await callback.message.edit_text(text, reply_markup=back_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "buy_gold")
async def cb_buy_gold(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    price = get_price()
    text = (
        "🛒 **Оберіть карточку (пакет голди):**\n\n"
        f"Актуальний курс: `1G = {price} грн`\n"
        "Натисніть на потрібну кількість нижче 👇"
    )
    await callback.message.edit_text(text, reply_markup=packs_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data.startswith("select_pack_"))
async def cb_select_pack(callback: types.CallbackQuery):
    pack_id = callback.data.replace("select_", "")
    pack = GOLD_PACKS.get(pack_id)
    if not pack:
        await callback.answer("Пакет не знайдено", show_alert=True)
        return

    total_uah = round(pack["gold"] * get_price(), 2)
    text = (
        f"🧾 **Оформлення замовлення: {pack['label']}**\n\n"
        f"💵 До оплати: **`{total_uah} грн`**\n\n"
        f"💳 **Реквізити для оплати (натисни, щоб скопіювати):**\n"
        f"`{CARD_RAW}`\n"
        f"*(Формат: {CARD_NUMBER})*\n\n"
        "📌 **Інструкція:**\n"
        "1. Перекажіть точну суму на вказану картку.\n"
        "2. Натисніть кнопку **«✅ Я оплатив»** нижче.\n"
        "3. Надішліть скриншот чека прямо сюди в чат."
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Я оплатив", callback_data=f"paid_{pack_id}")
    kb.button(text="◀️ Обрати іншу карточку", callback_data="buy_gold")
    kb.adjust(1)

    await callback.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data.startswith("paid_pack_"))
async def cb_paid(callback: types.CallbackQuery, state: FSMContext):
    pack_id = callback.data.replace("paid_", "")
    pack = GOLD_PACKS.get(pack_id)
    if not pack:
        await callback.answer("Пакет не знайдено", show_alert=True)
        return

    total_uah = round(pack["gold"] * get_price(), 2)
    await state.set_state(PaymentState.waiting_for_receipt)
    await state.update_data(
        pack_label=pack["label"],
        total_uah=total_uah,
        amount_gold=pack["gold"]
    )

    text = (
        "📤 **Надішліть чек про оплату**\n\n"
        f"• Пакет: **{pack['label']}**\n"
        f"• Сума: **`{total_uah} грн`**\n\n"
        "Відправте **фото (скриншот)** або **файл (PDF)** квитанції у чат 👇"
    )
    await callback.message.edit_text(text, reply_markup=cancel_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.message(PaymentState.waiting_for_receipt, F.photo | F.document)
async def handle_receipt(message: types.Message, state: FSMContext):
    data = await state.get_data()
    pack_label = data.get("pack_label", "Невідомий пакет")
    total_uah = float(data.get("total_uah", 0))
    amount_gold = float(data.get("amount_gold", 0))
    user_id = message.from_user.id
    username = f"@{message.from_user.username}" if message.from_user.username else "Без юзернейму"

    order_id = str(int(time.time() * 1000))
    db["orders"][order_id] = {
        "user_id": user_id,
        "username": username,
        "pack_label": pack_label,
        "gold": amount_gold,
        "uah": total_uah,
        "status": "pending",
    }
    save_db(db)

    caption_admin = (
        f"🧾 **НОВИЙ ЧЕК #{order_id}**\n\n"
        f"👤 Покупець: {username}\n"
        f"🆔 ID: `{user_id}`\n"
        f"📦 Пакет: **{pack_label}**\n"
        f"🪙 До нарахування: **`{amount_gold} G`**\n"
        f"💵 Сума: **`{total_uah} грн`**\n"
        f"💳 Картка: `{CARD_RAW}`"
    )

    try:
        if message.photo:
            await bot.send_photo(
                ADMIN_ID,
                message.photo[-1].file_id,
                caption=caption_admin,
                reply_markup=order_review_kb(order_id),
                parse_mode="Markdown"
            )
        elif message.document:
            await bot.send_document(
                ADMIN_ID,
                message.document.file_id,
                caption=caption_admin,
                reply_markup=order_review_kb(order_id),
                parse_mode="Markdown"
            )
    except Exception as e:
        logging.error(f"Помилка відправки чека адміну: {e}")

    await state.clear()
    await message.answer(
        "✅ **Дякуємо! Чек отримано.**\n\n"
        f"Замовлення `#{order_id}` передано адміністратору на перевірку. "
        "Щойно оплату підтвердять — голда автоматично прийде на твій баланс!",
        reply_markup=main_menu_kb(user_id),
        parse_mode="Markdown"
    )

@dp.message(PaymentState.waiting_for_receipt)
async def handle_wrong_receipt(message: types.Message):
    await message.answer(
        "⚠️ Надішліть саме **фото (скриншот)** або **файл (PDF)** чека.",
        reply_markup=cancel_kb(),
        parse_mode="Markdown"
    )

@dp.callback_query(F.data == "sell_gold")
async def cb_sell_gold(callback: types.CallbackQuery):
    sell_rate = round(get_price() * 0.85, 2)
    text = (
        "📤 **Продаж голди**\n\n"
        f"Ми скупляємо за курсом: `1G = {sell_rate} грн`\n"
        "Виплати на картку (Monobank / Приват24).\n\n"
        "Щоб продати голду, напишіть менеджеру кількість та банк 👇"
    )
    kb = InlineKeyboardBuilder()
    kb.button(text="✍️ Продати голду", url=SUPPORT_URL)
    kb.button(text="◀️ Назад в меню", callback_data="main_menu")
    kb.adjust(1)
    await callback.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode="Markdown")
    await callback.answer()

# --- ПІДТВЕРДЖЕННЯ / ВІДХИЛЕННЯ ЧЕКА АДМІНОМ ---
@dp.callback_query(F.data.startswith("ord_ok_"))
async def cb_order_confirm(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Немає доступу", show_alert=True)
        return

    order_id = callback.data.replace("ord_ok_", "")
    order = db["orders"].get(order_id)
    if not order:
        await callback.answer("Замовлення не знайдено", show_alert=True)
        return
    if order["status"] != "pending":
        await callback.answer("Це замовлення вже оброблено!", show_alert=True)
        return

    order["status"] = "confirmed"
    user_id = int(order["user_id"])
    gold = float(order["gold"])
    user = get_user(user_id)
    user["balance_gold"] = round(float(user.get("balance_gold", 0)) + gold, 2)
    user["deals"] = int(user.get("deals", 0)) + 1
    save_db(db)

    new_caption = (callback.message.caption or "") + f"\n\n✅ **ПІДТВЕРДЖЕНО!** Нараховано `{gold} G`."
    await callback.message.edit_caption(caption=new_caption, reply_markup=None, parse_mode="Markdown")
    await callback.answer(f"Нараховано {gold} G!", show_alert=True)

    try:
        await bot.send_message(
            user_id,
            "🎉 **Оплату підтверджено!**\n\n"
            f"На ваш баланс у **JUST GOLD** автоматично нараховано **`{gold} G`**.\n"
            f"💰 Ваш поточний баланс: **`{user['balance_gold']} G`**",
            reply_markup=main_menu_kb(user_id),
            parse_mode="Markdown"
        )
    except Exception:
        pass

@dp.callback_query(F.data.startswith("ord_no_"))
async def cb_order_reject(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Немає доступу", show_alert=True)
        return

    order_id = callback.data.replace("ord_no_", "")
    order = db["orders"].get(order_id)
    if not order:
        await callback.answer("Замовлення не знайдено", show_alert=True)
        return
    if order["status"] != "pending":
        await callback.answer("Це замовлення вже оброблено!", show_alert=True)
        return

    order["status"] = "rejected"
    user_id = int(order["user_id"])
    save_db(db)

    new_caption = (callback.message.caption or "") + "\n\n❌ **ВІДХИЛЕНО!**"
    await callback.message.edit_caption(caption=new_caption, reply_markup=None, parse_mode="Markdown")
    await callback.answer("Замовлення відхилено.", show_alert=True)

    try:
        await bot.send_message(
            user_id,
            f"❌ **Замовлення `#{order_id}` відхилено.**\n\n"
            "Оплату не вдалося підтвердити. Якщо виникла помилка — зверніться у підтримку 👇",
            reply_markup=main_menu_kb(user_id),
            parse_mode="Markdown"
        )
    except Exception:
        pass

# --- АДМІН-ПАНЕЛЬ ---
async def render_admin_panel(target: types.Message | types.CallbackQuery, state: FSMContext):
    await state.clear()
    text = (
        "🛠 **Адмін-панель JUST GOLD**\n\n"
        f"💸 Поточний курс: **`1G = {get_price()} грн`**\n"
        f"👥 Користувачів у базі: **`{len(db['users'])}`**\n\n"
        "Оберіть дію:"
    )
    if isinstance(target, types.CallbackQuery):
        await target.message.edit_text(text, reply_markup=admin_kb(), parse_mode="Markdown")
        await target.answer()
    else:
        await target.answer(text, reply_markup=admin_kb(), parse_mode="Markdown")

@dp.message(Command("admin"))
async def cmd_admin(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await render_admin_panel(message, state)

@dp.callback_query(F.data == "admin_panel")
async def cb_admin_panel(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Немає доступу", show_alert=True)
        return
    await render_admin_panel(callback, state)

@dp.callback_query(F.data == "adm_stats")
async def cb_adm_stats(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    users = db["users"]
    banned_count = sum(1 for u in users.values() if u.get("banned"))
    total_gold = round(sum(float(u.get("balance_gold", 0)) for u in users.values()), 2)
    text = (
        "📊 **Статистика бота**\n\n"
        f"• Всього користувачів: **{len(users)}**\n"
        f"• Забанено: **{banned_count}**\n"
        f"• Сумарно голди на балансах: **{total_gold} G**\n"
        f"• Поточний курс: **{get_price()} грн / 1G**"
    )
    await callback.message.edit_text(text, reply_markup=admin_cancel_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "adm_ban")
async def cb_adm_ban(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminState.ban_user)
    await callback.message.edit_text("🚫 Введіть **ID гравця**, якого потрібно забанити:", reply_markup=admin_cancel_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.message(AdminState.ban_user)
async def process_ban(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    uid = message.text.strip()
    if not uid.isdigit():
        await message.answer("⚠️ ID має бути числом. Спробуйте ще раз:", reply_markup=admin_cancel_kb())
        return
    user = get_user(int(uid))
    user["banned"] = True
    save_db(db)
    await state.clear()
    await message.answer(f"🚫 Гравець `{uid}` забанений.", reply_markup=admin_kb(), parse_mode="Markdown")

@dp.callback_query(F.data == "adm_unban")
async def cb_adm_unban(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminState.unban_user)
    await callback.message.edit_text("✅ Введіть **ID гравця**, якого потрібно розбанити:", reply_markup=admin_cancel_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.message(AdminState.unban_user)
async def process_unban(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    uid = message.text.strip()
    if not uid.isdigit():
        await message.answer("⚠️ ID має бути числом. Спробуйте ще раз:", reply_markup=admin_cancel_kb())
        return
    user = get_user(int(uid))
    user["banned"] = False
    save_db(db)
    await state.clear()
    await message.answer(f"✅ Гравець `{uid}` розбанений.", reply_markup=admin_kb(), parse_mode="Markdown")

@dp.callback_query(F.data == "adm_give_gold")
async def cb_adm_give_gold(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminState.give_gold_id)
    await callback.message.edit_text("🪙 Введіть **ID гравця**, якому видати голду:", reply_markup=admin_cancel_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.message(AdminState.give_gold_id)
async def process_give_gold_id(message: types.Message, state: FSMContext):
    uid = message.text.strip()
    if not uid.isdigit():
        await message.answer("⚠️ ID має бути числом.", reply_markup=admin_cancel_kb())
        return
    await state.update_data(target_uid=uid)
    await state.set_state(AdminState.give_gold_amount)
    await message.answer(f"Введіть кількість голди для видачі гравцю `{uid}`:", reply_markup=admin_cancel_kb(), parse_mode="Markdown")

@dp.message(AdminState.give_gold_amount)
async def process_give_gold_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", ".").strip())
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Введіть додатне число.", reply_markup=admin_cancel_kb())
        return
    data = await state.get_data()
    uid = data["target_uid"]
    user = get_user(int(uid))
    user["balance_gold"] = round(float(user.get("balance_gold", 0)) + amount, 2)
    save_db(db)
    await state.clear()
    try:
        await bot.send_message(int(uid), f"🪙 Вам нараховано **{amount} G** на баланс у **JUST GOLD**!", parse_mode="Markdown")
    except Exception:
        pass
    await message.answer(
        f"✅ Видано **{amount} G** гравцю `{uid}`. Новий баланс: **{user['balance_gold']} G**.",
        reply_markup=admin_kb(),
        parse_mode="Markdown"
    )

@dp.callback_query(F.data == "adm_take_gold")
async def cb_adm_take_gold(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminState.take_gold_id)
    await callback.message.edit_text("➖ Введіть **ID гравця**, у якого забрати голду:", reply_markup=admin_cancel_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.message(AdminState.take_gold_id)
async def process_take_gold_id(message: types.Message, state: FSMContext):
    uid = message.text.strip()
    if not uid.isdigit():
        await message.answer("⚠️ ID має бути числом.", reply_markup=admin_cancel_kb())
        return
    await state.update_data(target_uid=uid)
    await state.set_state(AdminState.take_gold_amount)
    await message.answer(f"Введіть кількість голди для списання у гравця `{uid}`:", reply_markup=admin_cancel_kb(), parse_mode="Markdown")

@dp.message(AdminState.take_gold_amount)
async def process_take_gold_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", ".").strip())
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Введіть додатне число.", reply_markup=admin_cancel_kb())
        return
    data = await state.get_data()
    uid = data["target_uid"]
    user = get_user(int(uid))
    current = float(user.get("balance_gold", 0))
    user["balance_gold"] = round(max(0.0, current - amount), 2)
    save_db(db)
    await state.clear()
    await message.answer(
        f"✅ Списано **{amount} G** у гравця `{uid}`. Новий баланс: **{user['balance_gold']} G**.",
        reply_markup=admin_kb(),
        parse_mode="Markdown"
    )

@dp.callback_query(F.data == "adm_set_price")
async def cb_adm_set_price(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminState.set_price)
    await callback.message.edit_text(
        f"💸 Поточний курс: **`{get_price()}` грн за 1G**\nВведіть новий курс (наприклад, `0.70`):",
        reply_markup=admin_cancel_kb(),
        parse_mode="Markdown"
    )
    await callback.answer()

@dp.message(AdminState.set_price)
async def process_set_price(message: types.Message, state: FSMContext):
    try:
        new_price = float(message.text.replace(",", ".").strip())
        if new_price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Введіть коректне число (наприклад, `0.70`).", reply_markup=admin_cancel_kb(), parse_mode="Markdown")
        return
    db["gold_price"] = round(new_price, 4)
    save_db(db)
    await state.clear()
    await message.answer(f"✅ Новий курс встановлено: **`1G = {get_price()} грн`**.", reply_markup=admin_kb(), parse_mode="Markdown")

@dp.callback_query(F.data == "adm_broadcast")
async def cb_adm_broadcast(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminState.broadcast)
    await callback.message.edit_text("📣 Напишіть повідомлення, яке отримають усі користувачі бота:", reply_markup=admin_cancel_kb(), parse_mode="Markdown")
    await callback.answer()

@dp.message(AdminState.broadcast)
async def process_broadcast(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    sent = 0
    failed = 0
    for uid_str, u_data in db["users"].items():
        if u_data.get("banned"):
            continue
        try:
            await bot.copy_message(chat_id=int(uid_str), from_chat_id=message.chat.id, message_id=message.message_id)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await state.clear()
    await message.answer(
        f"📣 Розсилку завершено!\n✅ Доставлено: **{sent}**\n❌ Помилок/заблоковано: **{failed}**",
        reply_markup=admin_kb(),
        parse_mode="Markdown"
    )

# --- ВЕБ-СЕРВЕР ДЛЯ 24/7 НА RENDER ---
async def handle_ping(request):
    return web.Response(text="JUST GOLD Bot is alive!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web_server()
    print("Бот JUST GOLD та веб-сервер запущено 24/7!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
