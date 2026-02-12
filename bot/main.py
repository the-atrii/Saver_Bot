import os
import asyncio
import uuid
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from yt_dlp import YoutubeDL

TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()

DOWNLOAD_DIR = "/downloads"

# Global simultaneous downloads count 
global_semaphore = asyncio.Semaphore(3)

# One user = one video at once 
active_users = set()


def get_formats(url):
    ydl_opts = {"quiet": True}
    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    formats = []
    for f in info["formats"]:
        if f.get("height") and f.get("filesize"):
            formats.append({
                "id": f["format_id"],
                "height": f["height"],
                "size": f["filesize"]
            })

    formats = sorted(formats, key=lambda x: x["height"], reverse=True)
    return info["title"], formats[:6]


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer("Отправь ссылку на YouTube видео")


@dp.message(F.text.startswith("http"))
async def handle_url(message: Message):
    user_id = message.from_user.id

    if user_id in active_users:
        await message.answer("⛔ Дождись окончания текущей загрузки")
        return

    url = message.text.strip()

    try:
        title, formats = await asyncio.to_thread(get_formats, url)
    except:
        await message.answer("Ошибка получения видео")
        return

    if not formats:
        await message.answer("Не удалось найти доступные качества")
        return

    buttons = []
    for f in formats:
        size_mb = round(f["size"] / 1024 / 1024, 1)
        text = f"{f['height']}p ({size_mb}MB)"
        cb = f"dl|{f['id']}|{url}"
        buttons.append([InlineKeyboardButton(text=text, callback_data=cb)])

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer(f"Выбери качество:\n{title}", reply_markup=kb)


@dp.callback_query(F.data.startswith("dl|"))
async def download_video(call: CallbackQuery):
    user_id = call.from_user.id

    if user_id in active_users:
        await call.answer("Видео уже скачивается", show_alert=True)
        return

    _, format_id, url = call.data.split("|")

    active_users.add(user_id)
    await call.message.edit_text("⏬ Скачиваю...")

    async with global_semaphore:
        filename = f"{DOWNLOAD_DIR}/{uuid.uuid4()}.mp4"

        def download():
            ydl_opts = {
                "format": format_id,
                "outtmpl": filename,
                "quiet": True,
            }
            with YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

        try:
            await asyncio.to_thread(download)

            with open(filename, "rb") as f:
                await call.message.answer_video(f)

        except Exception:
            await call.message.answer("Ошибка при загрузке")

        finally:
            if os.path.exists(filename):
                os.remove(filename)

            active_users.remove(user_id)

    await call.message.delete()
    await call.answer()


async def main():
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
