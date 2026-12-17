"""Telegram launcher for the Mini App.

Run after installing requirements and setting BOT_TOKEN + WEB_APP_URL.
The bot does not contain secrets; Telegram Stars are confirmed server-side
in the successful_payment handler before a subscription is activated.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramNetworkError
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    PreCheckoutQuery,
    BotCommand,
    WebAppInfo,
)

router = Router()
WEB_APP_URL = os.environ["WEB_APP_URL"]
MONTHLY_STARS = int(os.getenv("MONTHLY_STARS", "300"))
APP_API_URL = os.getenv("APP_API_URL", "http://127.0.0.1:8000")
def app_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть Astro App ✦", web_app=WebAppInfo(url=WEB_APP_URL))
    ]])


async def register_bot_user(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    payload = {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "username": user.username,
        "language_code": user.language_code,
    }
    request = urllib.request.Request(
        f"{APP_API_URL}/api/register-user",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "X-Bot-Token": os.environ.get("BOT_TOKEN", "")},
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            pass
    except (OSError, ValueError):
        # Registration must not prevent the bot from answering the user.
        pass


def open_bot_invitation(user_id: int, token: str) -> dict:
    request = urllib.request.Request(
        f"{APP_API_URL}/api/invitations/open",
        data=json.dumps({"userId": str(user_id), "token": token}).encode(),
        headers={"Content-Type": "application/json", "X-Bot-Token": os.environ.get("BOT_TOKEN", "")},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


@router.message(CommandStart())
async def start(message: Message, command: CommandObject) -> None:
    await register_bot_user(message)
    match = re.fullmatch(r"compat_([A-Za-z0-9_-]{10,100})", command.args or "")
    if match:
        try:
            invitation = await asyncio.to_thread(open_bot_invitation, message.from_user.id, match.group(1))
        except (OSError, ValueError, urllib.error.HTTPError):
            await message.answer("Приглашение недоступно или срок ссылки истёк.")
            return
        separator = "&" if "?" in WEB_APP_URL else "?"
        invite_url = f"{WEB_APP_URL}{separator}invite={match.group(1)}"
        await message.answer(
            f"{invitation['senderName']} отправил(а) вам приглашение на сравнение совместимости. "
            "Откройте карточку, чтобы увидеть отправителя и решить, согласиться или отказаться.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Открыть приглашение", web_app=WebAppInfo(url=invite_url))
            ]]),
        )
        return
    await message.answer(
        "Добро пожаловать в Astro App ✦\n"
        "Постройте карту рождения, изучите числа и получите подсказки для саморефлексии.",
        reply_markup=app_keyboard(),
    )


@router.message(Command("admin"))
async def admin(message: Message) -> None:
    await register_bot_user(message)
    from app import admin_ids
    if str(message.from_user.id) not in admin_ids():
        await message.answer("Доступ запрещён.")
        return
    await message.answer("Админ-панель Astro App:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть админ-панель", web_app=WebAppInfo(url=f"{WEB_APP_URL.rstrip('/')}/admin"))
    ]]))


@router.message(F.text == "/subscribe")
async def subscribe(message: Message, bot: Bot) -> None:
    await register_bot_user(message)
    def create_link() -> str:
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/createInvoiceLink",
            data=json.dumps({
                "title": "Astro App · месяц",
                "description": "Персональные прогнозы, совместимость и ежедневные подсказки.",
                "payload": f"subscription:monthly:{message.from_user.id}",
                "currency": "XTR",
                "prices": [{"label": "Месячная подписка", "amount": MONTHLY_STARS}],
                "subscription_period": 2592000,
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            result = json.loads(response.read())
        if not result.get("ok"):
            raise ValueError("Не удалось создать счёт Stars")
        return result["result"]
    link = await asyncio.to_thread(create_link)
    await message.answer("Подписка на 30 дней ✦", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Оплатить Stars", url=link)]]))


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    valid = query.invoice_payload == f"subscription:monthly:{query.from_user.id}"
    await query.answer(ok=valid, error_message=None if valid else "Некорректный счёт")


@router.message(F.successful_payment)
async def successful_payment(message: Message) -> None:
    payment = message.successful_payment
    payload = {
        "userId": str(message.from_user.id),
        "plan": "monthly",
        "telegramPaymentChargeId": payment.telegram_payment_charge_id,
        "invoicePayload": payment.invoice_payload,
        "subscriptionExpirationDate": payment.subscription_expiration_date,
    }
    request = urllib.request.Request(
        f"{APP_API_URL}/api/subscribe",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "X-Bot-Token": os.environ["BOT_TOKEN"]},
    )
    with urllib.request.urlopen(request, timeout=10):
        pass
    await message.answer(
        "Оплата получена ✦\n"
        "Подписка активирована. Вернитесь в приложение для доступа к отчётам.",
        reply_markup=app_keyboard(),
    )


@router.message(F.chat.type == "private", F.text)
async def receive_support_message(message: Message) -> None:
    if not message.from_user or message.text.startswith("/"):
        return
    await register_bot_user(message)
    request = urllib.request.Request(
        f"{APP_API_URL}/api/bot-feedback",
        data=json.dumps({"userId": str(message.from_user.id), "message": message.text}).encode(),
        headers={"Content-Type": "application/json", "X-Bot-Token": os.environ["BOT_TOKEN"]},
    )
    try:
        await asyncio.to_thread(lambda: urllib.request.urlopen(request, timeout=10).close())
    except (OSError, ValueError):
        await message.answer("Не удалось доставить сообщение. Попробуйте позже.")
        return
    await message.answer("Сообщение передано администратору. Ответ придёт сюда.")


async def configure_bot(bot: Bot) -> None:
    await bot.set_my_commands([
        BotCommand(command="start", description="Открыть Astro App"),
        BotCommand(command="subscribe", description="Оформить подписку Stars"),
        BotCommand(command="admin", description="Админ-панель"),
    ])
    await bot.set_chat_menu_button(menu_button={"type": "web_app", "text": "Astro App", "web_app": WebAppInfo(url=WEB_APP_URL)})


async def notification_loop(bot: Bot) -> None:
    while True:
        try:
            from app import is_active_subscription, read_data, write_data
            data = read_data()
            changed = False
            for user in data.get("users", {}).values():
                    subscription = user.get("subscription") or {}
                    telegram_id = user.get("telegramId")
                    settings = user.get("preferences") or {}
                    frequency = settings.get("frequency", "off")
                    try:
                        local_now = datetime.now(ZoneInfo(settings.get("timezone", "Europe/Moscow")))
                    except (KeyError, ValueError):
                        continue
                    today = local_now.date().isoformat()
                    last_sent = user.get("lastNotificationAt", "")
                    due = (frequency == "daily" and last_sent != today) or (frequency == "weekly" and local_now.weekday() == 0 and last_sent != today)
                    if telegram_id and is_active_subscription(subscription) and due and local_now.hour == settings.get("hour", 9):
                        card = {"name": "Карта дня"}
                        try:
                            with urllib.request.urlopen(f"{APP_API_URL}/api/tarot/card-of-day?userId={telegram_id}", timeout=10) as response:
                                card = json.loads(response.read()).get("card", card)
                        except (OSError, ValueError, KeyError):
                            pass
                        try:
                            topics = settings.get("topics") or ["общий"]
                            topic_prompts = {"общий": "Заметьте одну важную мысль дня.", "отношения": "Найдите время для спокойного разговора.", "работа": "Выберите один посильный шаг.", "самочувствие": "Оставьте место для отдыха."}
                            guidance = "\n".join(f"{topic.capitalize()}: {topic_prompts[topic]}" for topic in topics if topic in topic_prompts)
                            await bot.send_message(telegram_id, f"✦ Карта дня: {card['name']}\n{card.get('shortUpright', 'Откройте приложение для подробностей.')}\n\n{guidance}", reply_markup=app_keyboard())
                            user["lastNotificationAt"] = today
                            changed = True
                        except Exception:
                            pass
            if changed:
                write_data(data)
        except Exception:
            pass
        await asyncio.sleep(600)


async def main() -> None:
    bot = Bot(os.environ["BOT_TOKEN"])
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    try:
        await configure_bot(bot)
    except TelegramNetworkError:
        # Polling has its own retry loop; menu configuration is also performed by the launcher.
        pass
    asyncio.create_task(notification_loop(bot))
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
