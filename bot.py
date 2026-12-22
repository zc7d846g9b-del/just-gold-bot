import asyncio
import json
import math
import os
import random
from typing import Any, Dict

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

# ================= НАЛАШТУВАННЯ =================
BOT_TOKEN = "9023564716:AAE-hiftR-hpYNKEyJXKjAmJO375P2OI7IY"
ADMIN_ID = 6192175811
CARD_NUMBER = "4323347362312867"
DB_FILE = "db.json"

DEFAULT_SUPPORT_URL = "https://t.me/Terax_Garant"
DEFAULT_REVIEWS_URL = "https://t.me/LedsInfo"
DEFAULT_GOLD_PRICE = 0.50  # грн за 1 голду

router = Router()


# ================= БАЗА ДАНИХ =================
def load_db() -> Dict[str, Any]:
    default_data = {
        "users": {},  # str(user_id): {"balance": float, "username": str}
        "settings": {
            "gold_price": DEFAULT_GOLD_PRICE,
            "support_url": DEFAULT_SUPPORT_URL,
            "reviews_url": DEFAULT_REVIEWS_URL,
        },
        "withdrawals": {},  # wd_id: {...}
        "games": {},  # str(user_id): game_state
    }
    if not os.path.exists(DB_FILE):
        save_db(default_data)
        return default_data
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return default_data
    data.setdefault("users", {})
    data.setdefault("settings", {})
    data["settings"].setdefault("gold_price", DEFAULT_GOLD_PRICE)
    data["settings"].setdefault("support_url", DEFAULT_SUPPORT_URL)
    data["settings"].setdefault("reviews_url", DEFAULT_REVIEWS_URL)
    data.setdefault("withdrawals", {})
    data.setdefault("games", {})
    return data


def save_db(data: Dict[str, Any]) -> None:
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def ensure_user(data: Dict[str, Any], user: types.User) -> Dict[str, Any]:
    uid = str(user.id)
    if uid not in data["users"]:
        data["users"][uid] = {
            "balance": 0.0,
            "username": user.username or user.full_name or "Гравець",
        }
    else:
        data["users"][uid]["username"] = user.username or user.full_name or data["users"][uid].get("username", "Гравець")
    return data["users"][uid]


# ================= СТАНИ FSM =================
class UserStates(StatesGroup):
    waiting_custom_gold = State()
    waiting_buy_receipt = State()
    waiting_withdraw_amount = State()
    waiting_withdraw_screen = State()
    waiting_game_bet = State()


class AdminStates(StatesGroup):
    waiting_new_price = State()
    waiting_support_url = State()
    waiting_reviews_url = State()
    waiting_give_gold_user = State()
    waiting_give_gold_amount = State()


# ================= КЛАВІАТУРИ =================
def main_menu_kb(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="💎 Купити голду"), KeyboardButton(text="💸 Вивести голду")],
        [KeyboardButton(text="🎮 Міні-ігри"), KeyboardButton(text="👛 Баланс")],
        [KeyboardButton(text="🛟 Підтримка"), KeyboardButton(text="⭐ Відгуки")],
    ]
    if is_admin:
        rows.append([KeyboardButton(text="🛠 Адмін-меню")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def buy_gold_kb(price: float) -> InlineKeyboardMarkup:
    packs = [100, 250, 500, 1000, 2500, 5000]
    buttons = [
        [
            InlineKeyboardButton(
                text=f"{p} GOLD — {round(p * price, 2)} грн",
                callback_data=f"buy_pack:{p}",
            )
        ]
        for p in packs
    ]
    buttons.append([InlineKeyboardButton(text="✍️ Своя кількість голди", callback_data="buy_custom")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def minigames_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💣 Мінер", callback_data="game_start:mines")],
            [InlineKeyboardButton(text="🐔 Курочка", callback_data="game_start:chicken")],
            [InlineKeyboardButton(text="🪜 Сходи (1 з 4)", callback_data="game_start:ladder")],
        ]
    )


def admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💰 Змінити ціну голди", callback_data="adm_price")],
            [InlineKeyboardButton(text="🛟 Змінити підтримку", callback_data="adm_support")],
            [InlineKeyboardButton(text="⭐ Змінити відгуки", callback_data="adm_reviews")],
            [InlineKeyboardButton(text="➕ Видати голду гравцю", callback_data="adm_give_gold")],
        ]
    )


# ================= СТАРТ ТА ГОЛОВНЕ МЕНЮ =================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    data = load_db()
    user = ensure_user(data, message.from_user)
    save_db(data)

    price = data["settings"]["gold_price"]
    await message.answer(
        f"👋 Вітаємо в <b>JUST GOLD</b>!\n\n"
        f"💰 Актуальна ціна: <b>{price} грн</b> за 1 GOLD\n"
        f"👛 Ваш баланс: <b>{round(user['balance'], 2)} GOLD</b>\n\n"
        f"Обирайте дію в меню нижче:",
        reply_markup=main_menu_kb(message.from_user.id == ADMIN_ID),
        parse_mode="HTML",
    )


@router.message(F.text == "👛 Баланс")
async def show_balance(message: Message) -> None:
    data = load_db()
    user = ensure_user(data, message.from_user)
    save_db(data)
    await message.answer(
        f"👛 Ваш баланс: <b>{round(user['balance'], 2)} GOLD</b>\n"
        f"💰 Ціна за 1 GOLD: <b>{data['settings']['gold_price']} грн</b>",
        parse_mode="HTML",
    )


@router.message(F.text == "🛟 Підтримка")
async def show_support(message: Message) -> None:
    data = load_db()
    url = data["settings"]["support_url"]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Написати в підтримку", url=url)]])
    await message.answer("🛟 Зв’язок із підтримкою:", reply_markup=kb)


@router.message(F.text == "⭐ Відгуки")
async def show_reviews(message: Message) -> None:
    data = load_db()
    url = data["settings"]["reviews_url"]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Переглянути відгуки", url=url)]])
    await message.answer("⭐ Наші відгуки:", reply_markup=kb)


# ================= КУПІВЛЯ ГОЛДИ =================
@router.message(F.text == "💎 Купити голду")
async def buy_menu(message: Message) -> None:
    data = load_db()
    ensure_user(data, message.from_user)
    save_db(data)
    price = data["settings"]["gold_price"]
    await message.answer(
        f"💎 Оберіть пакет або введіть свою кількість голди.\n"
        f"Актуальна ціна: <b>{price} грн / GOLD</b>",
        reply_markup=buy_gold_kb(price),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "buy_custom")
async def buy_custom_start(call: CallbackQuery, state: FSMContext) -> None:
    data = load_db()
    price = data["settings"]["gold_price"]
    await state.set_state(UserStates.waiting_custom_gold)
    await call.message.answer(
        f"✍️ Введіть кількість голди, яку хочете купити (ціна: <b>{price} грн / GOLD</b>):",
        parse_mode="HTML",
    )
    await call.answer()


@router.message(UserStates.waiting_custom_gold)
async def buy_custom_amount(message: Message, state: FSMContext) -> None:
    try:
        gold = float(message.text.replace(",", "."))
        if gold <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Введіть коректне число більше 0.")
        return

    data = load_db()
    price = data["settings"]["gold_price"]
    total = round(gold * price, 2)
    await state.update_data(buy_gold=gold, buy_total=total)
    await state.set_state(UserStates.waiting_buy_receipt)
    await message.answer(
        f"💳 До оплати: <b>{total} грн</b> за <b>{gold} GOLD</b>\n"
        f"Картка: <code>{CARD_NUMBER}</code>\n\n"
        f"Після оплати надішліть сюди скріншот квитанції.",
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("buy_pack:"))
async def buy_pack(call: CallbackQuery, state: FSMContext) -> None:
    gold = float(call.data.split(":")[1])
    data = load_db()
    price = data["settings"]["gold_price"]
    total = round(gold * price, 2)
    await state.update_data(buy_gold=gold, buy_total=total)
    await state.set_state(UserStates.waiting_buy_receipt)
    await call.message.answer(
        f"💳 До оплати: <b>{total} грн</b> за <b>{gold} GOLD</b>\n"
        f"Картка: <code>{CARD_NUMBER}</code>\n\n"
        f"Надішліть скріншот оплати в цей чат.",
        parse_mode="HTML",
    )
    await call.answer()


@router.message(UserStates.waiting_buy_receipt)
async def receive_buy_receipt(message: Message, state: FSMContext, bot: Bot) -> None:
    st = await state.get_data()
    gold = st.get("buy_gold", 0)
    total = st.get("buy_total", 0)
    uid = message.from_user.id

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Зарахувати голду",
                    callback_data=f"approve_buy:{uid}:{gold}",
                )
            ]
        ]
    )
    text = (
        f"📥 <b>Нова заявка на купівлю</b>\n"
        f"Гравець: @{message.from_user.username or 'без_юзернейму'} (<code>{uid}</code>)\n"
        f"Кількість: <b>{gold} GOLD</b>\n"
        f"Сума: <b>{total} грн</b>"
    )
    if message.photo:
        await bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=text, reply_markup=kb, parse_mode="HTML")
    else:
        await bot.send_message(ADMIN_ID, text + f"\nПовідомлення: {message.text}", reply_markup=kb, parse_mode="HTML")

    await state.clear()
    await message.answer("✅ Скріншот надіслано адміністратору. Очікуйте зарахування.")


@router.callback_query(F.data.startswith("approve_buy:"))
async def approve_buy(call: CallbackQuery, bot: Bot) -> None:
    if call.from_user.id != ADMIN_ID:
        await call.answer("Немає доступу", show_alert=True)
        return
    _, uid_s, gold_s = call.data.split(":")
    gold = float(gold_s)
    data = load_db()
    if uid_s not in data["users"]:
        data["users"][uid_s] = {"balance": 0.0, "username": "Гравець"}
    data["users"][uid_s]["balance"] = round(data["users"][uid_s]["balance"] + gold, 2)
    save_db(data)

    await bot.send_message(int(uid_s), f"🎉 На ваш баланс зараховано <b>{gold} GOLD</b>!", parse_mode="HTML")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Зараховано!")


# ================= ВИВЕДЕННЯ ГОЛДИ (+20%) =================
@router.message(F.text == "💸 Вивести голду")
async def withdraw_start(message: Message, state: FSMContext) -> None:
    data = load_db()
    user = ensure_user(data, message.from_user)
    save_db(data)
    await state.set_state(UserStates.waiting_withdraw_amount)
    await message.answer(
        f"💸 Яку кількість голди ви хочете вивести?\n"
        f"Ваш баланс: <b>{round(user['balance'], 2)} GOLD</b>\n"
        f"Комісія ринку/виводу: <b>+20%</b> до суми виставлення.",
        parse_mode="HTML",
    )


@router.message(UserStates.waiting_withdraw_amount)
async def withdraw_amount(message: Message, state: FSMContext, bot: Bot) -> None:
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Введіть коректну суму голди.")
        return

    data = load_db()
    user = ensure_user(data, message.from_user)
    if user["balance"] < amount:
        await message.answer(
            f"❌ Недостатньо голди на балансі. Доступно: <b>{round(user['balance'], 2)} GOLD</b>.",
            parse_mode="HTML",
        )
        return

    market_price = math.ceil(amount * 1.20)
    wd_id = f"wd_{message.from_user.id}_{random.randint(1000, 9999)}"
    data["withdrawals"][wd_id] = {
        "user_id": message.from_user.id,
        "username": message.from_user.username or message.from_user.full_name,
        "amount": amount,
        "market_price": market_price,
        "status": "pending",
    }
    save_db(data)
    await state.clear()

    await message.answer(
        f"🔫 Виставте <b>будь-який USP</b> за <b>{market_price} GOLD</b> "
        f"(ваша сума {amount} + 20% комісії).\n\n"
        f"Заявку передано адміністратору. Очікуйте підтвердження.",
        parse_mode="HTML",
    )

    adm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Голда на акаунті", callback_data=f"wd_ready:{wd_id}")]
        ]
    )
    await bot.send_message(
        ADMIN_ID,
        f"📤 <b>Заявка на вивід #{wd_id}</b>\n"
        f"Гравець: @{message.from_user.username or 'без_юзернейму'} (<code>{message.from_user.id}</code>)\n"
        f"Списати з балансу: <b>{amount} GOLD</b>\n"
        f"Виставити USP за: <b>{market_price} GOLD</b> (+20%)",
        reply_markup=adm_kb,
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("wd_ready:"))
async def wd_gold_on_account(call: CallbackQuery, bot: Bot) -> None:
    if call.from_user.id != ADMIN_ID:
        await call.answer("Немає доступу", show_alert=True)
        return

    wd_id = call.data.split(":", 1)[1]
    data = load_db()
    wd = data["withdrawals"].get(wd_id)
    if not wd:
        await call.answer("Заявку не знайдено", show_alert=True)
        return

    wd["status"] = "waiting_screen"
    save_db(data)

    uid = wd["user_id"]
    market_price = wd["market_price"]
    await bot.send_message(
        uid,
        f"✅ Голда на акаунті! Виставте <b>будь-який USP</b> за <b>{market_price} GOLD</b> "
        f"та надішліть сюди <b>скріншот</b>, що скин виставлено.",
        parse_mode="HTML",
    )
    # Зберігаємо активну заявку для скріншоту користувача
    data["games"][f"wd_wait_{uid}"] = wd_id
    save_db(data)

    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Клієнту надіслано повідомлення!")


@router.message(F.photo)
async def handle_user_photo_withdraw(message: Message, bot: Bot) -> None:
    uid = message.from_user.id
    data = load_db()
    wd_id = data["games"].get(f"wd_wait_{uid}")
    if not wd_id or wd_id not in data["withdrawals"]:
        return

    wd = data["withdrawals"][wd_id]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💸 Списати голду з балансу",
                    callback_data=f"wd_deduct:{wd_id}",
                )
            ]
        ]
    )
    await bot.send_photo(
        ADMIN_ID,
        message.photo[-1].file_id,
        caption=(
            f"🖼 <b>Скріншот виставленого скіна ({wd_id})</b>\n"
            f"Гравець: <code>{uid}</code>\n"
            f"Сума до списання: <b>{wd['amount']} GOLD</b>\n"
            f"Ціна USP: <b>{wd['market_price']} GOLD</b>"
        ),
        reply_markup=kb,
        parse_mode="HTML",
    )
    await message.answer("📸 Скріншот відправлено адміністратору. Очікуйте списання голди.")


@router.callback_query(F.data.startswith("wd_deduct:"))
async def wd_deduct_balance(call: CallbackQuery, bot: Bot) -> None:
    if call.from_user.id != ADMIN_ID:
        await call.answer("Немає доступу", show_alert=True)
        return

    wd_id = call.data.split(":", 1)[1]
    data = load_db()
    wd = data["withdrawals"].get(wd_id)
    if not wd or wd.get("status") == "done":
        await call.answer("Вже оброблено", show_alert=True)
        return

    uid_s = str(wd["user_id"])
    amount = float(wd["amount"])
    user = data["users"].get(uid_s, {"balance": 0.0})
    user["balance"] = max(0.0, round(user["balance"] - amount, 2))
    data["users"][uid_s] = user
    wd["status"] = "done"
    data["games"].pop(f"wd_wait_{wd['user_id']}", None)
    save_db(data)

    await bot.send_message(
        wd["user_id"],
        f"✅ Скин перевірено! З вашого балансу списано <b>{amount} GOLD</b>. Дякуємо за угоду!",
        parse_mode="HTML",
    )
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Голду списано!")


# ================= МІНІ-ІГРИ =================
@router.message(F.text == "🎮 Міні-ігри")
async def minigames_menu(message: Message) -> None:
    await message.answer(
        "🎮 <b>Міні-ігри JUST GOLD</b>\n\n"
        "• <b>Мінер</b> — відкривайте безпечні клітинки\n"
        "• <b>Курочка</b> — перебігайте дорогу, щоб не збила машина\n"
        "• <b>Сходи</b> — оберіть точні сходи з 4",
        reply_markup=minigames_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("game_start:"))
async def game_start(call: CallbackQuery, state: FSMContext) -> None:
    game_type = call.data.split(":")[1]
    await state.update_data(game_type=game_type)
    await state.set_state(UserStates.waiting_game_bet)
    await call.message.answer("🎲 Введіть ставку в <b>GOLD</b> (наприклад, <code>20</code>):", parse_mode="HTML")
    await call.answer()


@router.message(UserStates.waiting_game_bet)
async def game_bet_received(message: Message, state: FSMContext) -> None:
    try:
        bet = float(message.text.replace(",", "."))
        if bet <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Введіть коректну ставку.")
        return

    data = load_db()
    user = ensure_user(data, message.from_user)
    if user["balance"] < bet:
        await message.answer(f"❌ Недостатньо балансу. У вас: <b>{round(user['balance'], 2)} GOLD</b>.", parse_mode="HTML")
        return

    user["balance"] = round(user["balance"] - bet, 2)
    st = await state.get_data()
    game_type = st.get("game_type", "mines")
    await state.clear()

    uid_s = str(message.from_user.id)
    if game_type == "mines":
        bombs = set(random.sample(range(9), 2))
        data["games"][uid_s] = {"type": "mines", "bet": bet, "bombs": list(bombs), "opened": [], "mult": 1.0}
        save_db(data)
        await message.answer("💣 <b>Мінер</b> почався! Оберіть клітинку:", reply_markup=mines_kb([], bet), parse_mode="HTML")

    elif game_type == "chicken":
        # 3 кроки, на кожному кроці є шанс, що зіб'є машина (35%)
        data["games"][uid_s] = {"type": "chicken", "bet": bet, "step": 0, "mult": 1.0}
        save_db(data)
        await message.answer(
            f"🐔 <b>Курочка</b> вийшла на дорогу! Ставка: <b>{bet} GOLD</b>",
            reply_markup=chicken_kb(0, bet),
            parse_mode="HTML",
        )

    elif game_type == "ladder":
        correct = random.randint(1, 4)
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text=f"🪜 {i}", callback_data=f"ladder_pick:{i}:{bet}:{correct}")
                    for i in range(1, 5)
                ]
            ]
        )
        save_db(data)
        await message.answer(
            f"🪜 <b>Сходи</b>: оберіть точні сходи з 4! Виграш: <b>{round(bet * 2.5, 2)} GOLD</b>",
            reply_markup=kb,
            parse_mode="HTML",
        )


def mines_kb(opened: list[int], bet: float) -> InlineKeyboardMarkup:
    rows = []
    for r in range(3):
        row = []
        for c in range(3):
            idx = r * 3 + c
            label = "💎" if idx in opened else "⬜"
            row.append(InlineKeyboardButton(text=label, callback_data=f"mine_open:{idx}"))
        rows.append(row)
    if opened:
        win = round(bet * (1 + 0.35 * len(opened)), 2)
        rows.append([InlineKeyboardButton(text=f"💰 Забрати {win} GOLD", callback_data="mine_take")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("mine_open:"))
async def mine_open(call: CallbackQuery) -> None:
    idx = int(call.data.split(":")[1])
    data = load_db()
    uid_s = str(call.from_user.id)
    g = data["games"].get(uid_s)
    if not g or g.get("type") != "mines":
        await call.answer("Гра не активна", show_alert=True)
        return
    if idx in g["bombs"]:
        data["games"].pop(uid_s, None)
        save_db(data)
        await call.message.edit_text(f"💥 БУМ! Ви натрапили на міну і втратили <b>{g['bet']} GOLD</b>.", parse_mode="HTML")
        return
    if idx not in g["opened"]:
        g["opened"].append(idx)
        save_db(data)
    await call.message.edit_reply_markup(reply_markup=mines_kb(g["opened"], g["bet"]))
    await call.answer("Безпечно!")


@router.callback_query(F.data == "mine_take")
async def mine_take(call: CallbackQuery) -> None:
    data = load_db()
    uid_s = str(call.from_user.id)
    g = data["games"].pop(uid_s, None)
    if not g or g.get("type") != "mines":
        await call.answer("Гра не активна", show_alert=True)
        return
    win = round(g["bet"] * (1 + 0.35 * len(g["opened"])), 2)
    data["users"][uid_s]["balance"] = round(data["users"][uid_s]["balance"] + win, 2)
    save_db(data)
    await call.message.edit_text(f"🎉 Ви забрали <b>{win} GOLD</b> у Мінері!", parse_mode="HTML")


def chicken_kb(step: int, bet: float) -> InlineKeyboardMarkup:
    mult = round(1 + 0.45 * (step + 1), 2)
    rows = [[InlineKeyboardButton(text=f"➡️ Крок {step + 1} (x{mult})", callback_data="chicken_step")]]
    if step > 0:
        win = round(bet * round(1 + 0.45 * step, 2), 2)
        rows.append([InlineKeyboardButton(text=f"💰 Забрати {win} GOLD", callback_data="chicken_take")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "chicken_step")
async def chicken_step(call: CallbackQuery) -> None:
    data = load_db()
    uid_s = str(call.from_user.id)
    g = data["games"].get(uid_s)
    if not g or g.get("type") != "chicken":
        await call.answer("Гра не активна", show_alert=True)
        return

    if random.random() < 0.35:
        data["games"].pop(uid_s, None)
        save_db(data)
        await call.message.edit_text(f"🚗 Курочку збила машина! Ви втратили <b>{g['bet']} GOLD</b>.", parse_mode="HTML")
        return

    g["step"] += 1
    save_db(data)
    await call.message.edit_text(
        f"🐔 Курочка пройшла ряд {g['step']}! Поточний множник: <b>x{round(1 + 0.45 * g['step'], 2)}</b>",
        reply_markup=chicken_kb(g["step"], g["bet"]),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "chicken_take")
async def chicken_take(call: CallbackQuery) -> None:
    data = load_db()
    uid_s = str(call.from_user.id)
    g = data["games"].pop(uid_s, None)
    if not g or g.get("type") != "chicken":
        await call.answer("Гра не активна", show_alert=True)
        return
    win = round(g["bet"] * round(1 + 0.45 * g["step"], 2), 2)
    data["users"][uid_s]["balance"] = round(data["users"][uid_s]["balance"] + win, 2)
    save_db(data)
    await call.message.edit_text(f"🎉 Курочка вижила! Виграш: <b>{win} GOLD</b>", parse_mode="HTML")


@router.callback_query(F.data.startswith("ladder_pick:"))
async def ladder_pick(call: CallbackQuery) -> None:
    _, pick_s, bet_s, correct_s = call.data.split(":")
    pick, correct, bet = int(pick_s), int(correct_s), float(bet_s)
    data = load_db()
    uid_s = str(call.from_user.id)
    if pick == correct:
        win = round(bet * 2.5, 2)
        data["users"][uid_s]["balance"] = round(data["users"][uid_s]["balance"] + win, 2)
        save_db(data)
        await call.message.edit_text(f"🪜 Точно! Правильні сходи №{correct}. Виграш: <b>{win} GOLD</b>", parse_mode="HTML")
    else:
        save_db(data)
        await call.message.edit_text(f"❌ Не ті сходи! Правильні були №{correct}. Втрачено <b>{bet} GOLD</b>.", parse_mode="HTML")


# ================= АДМІН-МЕНЮ =================
@router.message(F.text == "🛠 Адмін-меню")
async def admin_menu(message: Message) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    data = load_db()
    s = data["settings"]
    await message.answer(
        f"🛠 <b>Адмін-меню</b>\n"
        f"Ціна голди: <b>{s['gold_price']} грн</b>\n"
        f"Підтримка: {s['support_url']}\n"
        f"Відгуки: {s['reviews_url']}",
        reply_markup=admin_menu_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "adm_price")
async def adm_price(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_new_price)
    await call.message.answer("💰 Введіть нову ціну за 1 GOLD (наприклад, <code>0.55</code>):", parse_mode="HTML")
    await call.answer()


@router.message(AdminStates.waiting_new_price)
async def adm_price_save(message: Message, state: FSMContext, bot: Bot) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    try:
        new_price = float(message.text.replace(",", "."))
        if new_price <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Невірна ціна.")
        return

    data = load_db()
    data["settings"]["gold_price"] = new_price
    save_db(data)
    await state.clear()

    sent = 0
    for uid_s in list(data["users"].keys()):
        try:
            await bot.send_message(
                int(uid_s),
                f"📢 <b>Оновлено ціну голди!</b>\nАктуальна ціна: <b>{new_price} грн</b> за 1 GOLD.",
                parse_mode="HTML",
            )
            sent += 1
        except Exception:
            pass
    await message.answer(f"✅ Нову ціну <b>{new_price} грн</b> збережено та розіслано {sent} гравцям.", parse_mode="HTML")


@router.callback_query(F.data == "adm_support")
async def adm_support(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_support_url)
    await call.message.answer("🛟 Введіть нове посилання на підтримку (https://t.me/...):")
    await call.answer()


@router.message(AdminStates.waiting_support_url)
async def adm_support_save(message: Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    data = load_db()
    data["settings"]["support_url"] = message.text.strip()
    save_db(data)
    await state.clear()
    await message.answer("✅ Посилання на підтримку оновлено.")


@router.callback_query(F.data == "adm_reviews")
async def adm_reviews(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_reviews_url)
    await call.message.answer("⭐ Введіть нове посилання на відгуки (https://t.me/...):")
    await call.answer()


@router.message(AdminStates.waiting_reviews_url)
async def adm_reviews_save(message: Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    data = load_db()
    data["settings"]["reviews_url"] = message.text.strip()
    save_db(data)
    await state.clear()
    await message.answer("✅ Посилання на відгуки оновлено.")


@router.callback_query(F.data == "adm_give_gold")
async def adm_give_gold(call: CallbackQuery, state: FSMContext) -> None:
    if call.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_give_gold_user)
    await call.message.answer("👤 Введіть Telegram ID гравця:")
    await call.answer()


@router.message(AdminStates.waiting_give_gold_user)
async def adm_give_gold_user(message: Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    await state.update_data(target_uid=message.text.strip())
    await state.set_state(AdminStates.waiting_give_gold_amount)
    await message.answer("💎 Скільки GOLD видати?")


@router.message(AdminStates.waiting_give_gold_amount)
async def adm_give_gold_amount(message: Message, state: FSMContext, bot: Bot) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    st = await state.get_data()
    uid_s = st["target_uid"]
    amount = float(message.text.replace(",", "."))
    data = load_db()
    if uid_s not in data["users"]:
        data["users"][uid_s] = {"balance": 0.0, "username": "Гравець"}
    data["users"][uid_s]["balance"] = round(data["users"][uid_s]["balance"] + amount, 2)
    save_db(data)
    await state.clear()
    await bot.send_message(int(uid_s), f"🎁 Вам нараховано <b>{amount} GOLD</b>!", parse_mode="HTML")
    await message.answer("✅ Голду видано.")


# ================= ВЕБ-СЕРВЕР ДЛЯ RENDER / UPTIMEROBOT =================
async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def main() -> None:
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    app = web.Application()
    app.router.add_get("/", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
