import asyncio
import json
import os
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
# Укажи свой Telegram ID в переменной окружения ADMIN_ID (например: 123456789)
# или впиши число прямо в строку по умолчанию ниже
ADMIN_IDS: set[int] = {
    int(uid.strip())
    for uid in os.getenv("ADMIN_ID", "0").split(",")
    if uid.strip().isdigit() and int(uid.strip()) > 0
}

DATA_FILE = Path(os.getenv("TARIFFS_FILE", "tariffs_data.json"))

DEFAULT_TARIFFS: dict[str, dict[str, Any]] = {
    "tariff_3d": {
        "title": "3 дня + один билет",
        "button_text": "3 дня + один билет — 50 ⭐",
        "description": "Доступ на 3 дня и начисление 1 билета сразу после оплаты.",
        "stars": 50,
    },
    "tariff_1m": {
        "title": "1 месяц + 5 билетов",
        "button_text": "1 месяц + 5 билетов — 100 ⭐",
        "description": "Доступ на 1 месяц и начисление 5 билетов сразу после оплаты.",
        "stars": 100,
    },
    "tariff_2m": {
        "title": "2 месяца + 10 билетов",
        "button_text": "2 месяца + 10 билетов — 200 ⭐",
        "description": "Доступ на 2 месяца и начисление 10 билетов сразу после оплаты.",
        "stars": 200,
    },
    "tariff_6m": {
        "title": "6 месяцев + 20 билетов",
        "button_text": "6 месяцев + 20 билетов — 500 ⭐",
        "description": "Доступ на 6 месяцев и начисление 20 билетов сразу после оплаты.",
        "stars": 500,
    },
}


class AdminStates(StatesGroup):
    waiting_new_title = State()
    waiting_new_button = State()
    waiting_new_stars = State()
    waiting_new_description = State()

    waiting_edit_title = State()
    waiting_edit_button = State()
    waiting_edit_stars = State()
    waiting_edit_description = State()


def load_tariffs() -> dict[str, dict[str, Any]]:
    if not DATA_FILE.exists():
        save_tariffs(DEFAULT_TARIFFS)
        return json.loads(json.dumps(DEFAULT_TARIFFS))
    try:
        raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and raw:
            return raw
    except Exception:
        pass
    return json.loads(json.dumps(DEFAULT_TARIFFS))


def save_tariffs(data: dict[str, dict[str, Any]]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


TARIFFS: dict[str, dict[str, Any]] = load_tariffs()


def is_admin(user_id: int | None) -> bool:
    return bool(user_id and user_id in ADMIN_IDS)


def main_menu_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for key, item in TARIFFS.items():
        btn_text = item.get("button_text") or f"{item['title']} — {item['stars']} ⭐"
        rows.append(
            [InlineKeyboardButton(text=btn_text, callback_data=f"view:{key}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def tariff_detail_keyboard(tariff_key: str, stars: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Оплатить {stars} ⭐",
                    callback_data=f"pay:{tariff_key}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Назад к тарифам",
                    callback_data="back_to_main",
                )
            ],
        ]
    )


def admin_panel_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for key, item in TARIFFS.items():
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"✏️ {item['title']} ({item['stars']} ⭐)",
                    callback_data=f"adm_open:{key}",
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="➕ Добавить тариф", callback_data="adm_add")]
    )
    rows.append(
        [InlineKeyboardButton(text="🏠 Главная страница", callback_data="back_to_main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_tariff_menu_keyboard(tariff_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Название", callback_data=f"adm_field:title:{tariff_key}"
                ),
                InlineKeyboardButton(
                    text="Кнопка", callback_data=f"adm_field:button:{tariff_key}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Стоимость ⭐", callback_data=f"adm_field:stars:{tariff_key}"
                ),
                InlineKeyboardButton(
                    text="Описание", callback_data=f"adm_field:desc:{tariff_key}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🗑 Удалить тариф", callback_data=f"adm_del:{tariff_key}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ К списку тарифов", callback_data="adm_home"
                )
            ],
        ]
    )


def cancel_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="adm_home")]
        ]
    )


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# --- Главная страница и просмотр тарифа ---


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    name = message.from_user.first_name if message.from_user else "друг"
    await message.answer(
        f"Привет, {name}! 👋\n\n"
        "Добро пожаловать на главную страницу бота. Выбери подходящий тариф ниже:",
        reply_markup=main_menu_keyboard(),
    )


@dp.callback_query(F.data == "back_to_main")
async def cb_back_to_main(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    name = callback.from_user.first_name if callback.from_user else "друг"
    await callback.message.answer(
        f"Привет, {name}! 👋\n\n"
        "Главная страница. Выбери тариф ниже:",
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("view:"))
async def cb_view_tariff(callback: CallbackQuery) -> None:
    tariff_key = callback.data.split(":", maxsplit=1)[1]
    tariff = TARIFFS.get(tariff_key)

    if not tariff:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    text = (
        f"<b>{tariff['title']}</b>\n\n"
        f"{tariff['description']}\n\n"
        f"Стоимость: <b>{tariff['stars']} ⭐</b>"
    )
    await callback.message.answer(
        text,
        parse_mode="HTML",
        reply_markup=tariff_detail_keyboard(tariff_key, int(tariff["stars"])),
    )
    await callback.answer()


# --- Оплата звёздами (XTR) ---


@dp.callback_query(F.data.startswith("pay:"))
async def cb_pay_tariff(callback: CallbackQuery) -> None:
    tariff_key = callback.data.split(":", maxsplit=1)[1]
    tariff = TARIFFS.get(tariff_key)

    if not tariff:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    stars = int(tariff["stars"])
    prices = [LabeledPrice(label=tariff["title"], amount=stars)]

    await callback.message.answer_invoice(
        title=tariff["title"],
        description=tariff["description"],
        payload=f"tariff:{tariff_key}:{callback.from_user.id}",
        provider_token="",
        currency="XTR",
        prices=prices,
    )
    await callback.answer()


@dp.pre_checkout_query()
async def on_pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    payment = message.successful_payment
    payload = payment.invoice_payload
    tariff_key = payload.split(":")[1] if ":" in payload else ""
    tariff = TARIFFS.get(tariff_key)
    title = tariff["title"] if tariff else "Тариф"

    await message.answer(
        f"✅ Оплата прошла успешно!\n\n"
        f"Тариф: <b>{title}</b>\n"
        f"Списано: <b>{payment.total_amount} ⭐</b>\n"
        f"ID платежа: <code>{payment.telegram_payment_charge_id}</code>",
        parse_mode="HTML",
    )


# --- Скрытая админ-панель (только по ADMIN_IDS) ---


@dp.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    await state.clear()
    await message.answer(
        "🛠 <b>Админ-панель</b>\n\n"
        "Выбери тариф для редактирования или добавь новый:",
        parse_mode="HTML",
        reply_markup=admin_panel_keyboard(),
    )


@dp.callback_query(F.data == "adm_home")
async def cb_adm_home(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return
    await state.clear()
    await callback.message.answer(
        "🛠 <b>Админ-панель</b>\n\n"
        "Выбери тариф для редактирования или добавь новый:",
        parse_mode="HTML",
        reply_markup=admin_panel_keyboard(),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("adm_open:"))
async def cb_adm_open_tariff(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return
    await state.clear()
    tariff_key = callback.data.split(":", maxsplit=1)[1]
    tariff = TARIFFS.get(tariff_key)
    if not tariff:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    info = (
        f"⚙️ <b>Настройка тарифа</b> (<code>{tariff_key}</code>)\n\n"
        f"• Название: <b>{tariff['title']}</b>\n"
        f"• Кнопка: <b>{tariff['button_text']}</b>\n"
        f"• Стоимость: <b>{tariff['stars']} ⭐</b>\n"
        f"• Описание: {tariff['description']}"
    )
    await callback.message.answer(
        info,
        parse_mode="HTML",
        reply_markup=admin_tariff_menu_keyboard(tariff_key),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("adm_field:"))
async def cb_adm_choose_field(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return

    _, field, tariff_key = callback.data.split(":", maxsplit=2)
    if tariff_key not in TARIFFS:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    await state.update_data(edit_tariff_key=tariff_key)

    prompts = {
        "title": (AdminStates.waiting_edit_title, "Введи новое <b>название</b> тарифа:"),
        "button": (
            AdminStates.waiting_edit_button,
            "Введи новый <b>текст кнопки</b> тарифа на главной странице:",
        ),
        "stars": (
            AdminStates.waiting_edit_stars,
            "Введи новую <b>стоимость в звёздах</b> (целое число больше 0):",
        ),
        "desc": (
            AdminStates.waiting_edit_description,
            "Введи новое <b>описание</b> тарифа:",
        ),
    }
    next_state, prompt_text = prompts[field]
    await state.set_state(next_state)
    await callback.message.answer(
        prompt_text, parse_mode="HTML", reply_markup=cancel_admin_keyboard()
    )
    await callback.answer()


@dp.message(AdminStates.waiting_edit_title)
async def msg_edit_title(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    data = await state.get_data()
    key = data.get("edit_tariff_key")
    if key in TARIFFS and message.text:
        TARIFFS[key]["title"] = message.text.strip()
        save_tariffs(TARIFFS)
        await state.clear()
        await message.answer(
            "✅ Название обновлено.",
            reply_markup=admin_tariff_menu_keyboard(key),
        )


@dp.message(AdminStates.waiting_edit_button)
async def msg_edit_button(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    data = await state.get_data()
    key = data.get("edit_tariff_key")
    if key in TARIFFS and message.text:
        TARIFFS[key]["button_text"] = message.text.strip()
        save_tariffs(TARIFFS)
        await state.clear()
        await message.answer(
            "✅ Текст кнопки обновлён.",
            reply_markup=admin_tariff_menu_keyboard(key),
        )


@dp.message(AdminStates.waiting_edit_stars)
async def msg_edit_stars(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    text = (message.text or "").strip()
    if not text.isdigit() or int(text) <= 0:
        await message.answer("Введите целое число больше 0, например: <code>150</code>", parse_mode="HTML")
        return
    data = await state.get_data()
    key = data.get("edit_tariff_key")
    if key in TARIFFS:
        TARIFFS[key]["stars"] = int(text)
        save_tariffs(TARIFFS)
        await state.clear()
        await message.answer(
            f"✅ Стоимость обновлена: <b>{int(text)} ⭐</b>.",
            parse_mode="HTML",
            reply_markup=admin_tariff_menu_keyboard(key),
        )


@dp.message(AdminStates.waiting_edit_description)
async def msg_edit_description(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    data = await state.get_data()
    key = data.get("edit_tariff_key")
    if key in TARIFFS and message.text:
        TARIFFS[key]["description"] = message.text.strip()
        save_tariffs(TARIFFS)
        await state.clear()
        await message.answer(
            "✅ Описание обновлено.",
            reply_markup=admin_tariff_menu_keyboard(key),
        )


@dp.callback_query(F.data.startswith("adm_del:"))
async def cb_adm_delete_tariff(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return
    await state.clear()
    tariff_key = callback.data.split(":", maxsplit=1)[1]
    if tariff_key in TARIFFS:
        del TARIFFS[tariff_key]
        save_tariffs(TARIFFS)
        await callback.message.answer(
            "🗑 Тариф удалён.", reply_markup=admin_panel_keyboard()
        )
    await callback.answer()


# --- Добавление нового тарифа ---


@dp.callback_query(F.data == "adm_add")
async def cb_adm_add_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer()
        return
    await state.set_state(AdminStates.waiting_new_title)
    await callback.message.answer(
        "➕ <b>Добавление нового тарифа (1/4)</b>\n\n"
        "Введи <b>название</b> тарифа:",
        parse_mode="HTML",
        reply_markup=cancel_admin_keyboard(),
    )
    await callback.answer()


@dp.message(AdminStates.waiting_new_title)
async def msg_new_title(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    if not message.text:
        return
    title = message.text.strip()
    await state.update_data(new_title=title)
    await state.set_state(AdminStates.waiting_new_button)
    await message.answer(
        "➕ <b>Добавление нового тарифа (2/4)</b>\n\n"
        f"Введи <b>текст кнопки</b> (или отправь <code>-</code>, чтобы использовать название тарифа):",
        parse_mode="HTML",
        reply_markup=cancel_admin_keyboard(),
    )


@dp.message(AdminStates.waiting_new_button)
async def msg_new_button(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    if not message.text:
        return
    data = await state.get_data()
    raw_btn = message.text.strip()
    btn_text = data["new_title"] if raw_btn == "-" else raw_btn
    await state.update_data(new_button=btn_text)
    await state.set_state(AdminStates.waiting_new_stars)
    await message.answer(
        "➕ <b>Добавление нового тарифа (3/4)</b>\n\n"
        "Введи <b>стоимость в звёздах</b> (целое число больше 0):",
        parse_mode="HTML",
        reply_markup=cancel_admin_keyboard(),
    )


@dp.message(AdminStates.waiting_new_stars)
async def msg_new_stars(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    text = (message.text or "").strip()
    if not text.isdigit() or int(text) <= 0:
        await message.answer("Введите целое число больше 0, например: <code>250</code>", parse_mode="HTML")
        return
    await state.update_data(new_stars=int(text))
    await state.set_state(AdminStates.waiting_new_description)
    await message.answer(
        "➕ <b>Добавление нового тарифа (4/4)</b>\n\n"
        "Введи <b>описание</b> тарифа:",
        parse_mode="HTML",
        reply_markup=cancel_admin_keyboard(),
    )


@dp.message(AdminStates.waiting_new_description)
async def msg_new_description(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return
    if not message.text:
        return
    data = await state.get_data()
    idx = 1
    while f"tariff_custom_{idx}" in TARIFFS:
        idx += 1
    new_key = f"tariff_custom_{idx}"

    TARIFFS[new_key] = {
        "title": data["new_title"],
        "button_text": data["new_button"],
        "stars": int(data["new_stars"]),
        "description": message.text.strip(),
    }
    save_tariffs(TARIFFS)
    await state.clear()
    await message.answer(
        f"✅ Новый тариф <b>{TARIFFS[new_key]['title']}</b> ({TARIFFS[new_key]['stars']} ⭐) добавлен!",
        parse_mode="HTML",
        reply_markup=admin_panel_keyboard(),
    )


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Не задана переменная окружения BOT_TOKEN")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
              
