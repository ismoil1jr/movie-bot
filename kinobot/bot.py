from dotenv import load_dotenv
load_dotenv()

import asyncio
import sys

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

import os
import django
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

import logging
import json
import subprocess
from pyrogram import Client, filters
from pyrogram.types import (
    Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
)
from asgiref.sync import sync_to_async
from kinobot.models import Movie, RequiredChannel, BotUser

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

API_ID    = int(os.getenv('API_ID', '0'))
API_HASH  = os.getenv('API_HASH', '')
BOT_TOKEN = os.getenv('BOT_TOKEN', '')

BOT_USERNAME = "@johon_kino_primyera_bot"

# Admin Telegram ID lari — broadcastni faqat shu adminlar yuboradi
ADMIN_IDS = list(map(int, os.getenv('ADMIN_IDS', '').split(','))) if os.getenv('ADMIN_IDS') else []

app = Client("kinobot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)


# ─── DB helpers ───────────────────────────────────────────────────────

@sync_to_async
def get_active_channels():
    return list(RequiredChannel.objects.filter(is_active=True))

@sync_to_async
def get_movie_by_code(code):
    try:
        return Movie.objects.get(code__iexact=code.strip(), is_active=True)
    except Movie.DoesNotExist:
        return None

@sync_to_async
def save_user(telegram_id, username, full_name):
    BotUser.objects.get_or_create(
        telegram_id=telegram_id,
        defaults={'username': username or '', 'full_name': full_name or ''}
    )

@sync_to_async
def save_file_id(movie_id, file_id):
    Movie.objects.filter(id=movie_id).update(file_id=file_id)

@sync_to_async
def get_all_user_ids():
    return list(BotUser.objects.filter(is_blocked=False).values_list('telegram_id', flat=True))

@sync_to_async
def get_users_count():
    return BotUser.objects.count()

@sync_to_async
def mark_user_blocked(telegram_id):
    BotUser.objects.filter(telegram_id=telegram_id).update(is_blocked=True)


# ─── Helpers ──────────────────────────────────────────────────────────

def is_admin(user_id):
    return user_id in ADMIN_IDS

async def check_subscriptions(client, user_id, channels):
    not_subscribed = []
    for ch in channels:
        try:
            member = await client.get_chat_member(ch.channel_id, user_id)
            if member.status.name in ['LEFT', 'BANNED', 'RESTRICTED']:
                not_subscribed.append(ch)
        except Exception:
            not_subscribed.append(ch)
    return not_subscribed

def build_keyboard(channels):
    buttons = []
    for i, ch in enumerate(channels, 1):
        buttons.append([InlineKeyboardButton(f"📢 {i} - {ch.name}", url=ch.channel_url)])
    buttons.append([InlineKeyboardButton("✅ Tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(buttons)

def get_video_duration(path):
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_format', path],
            capture_output=True, text=True, timeout=10
        )
        data = json.loads(result.stdout)
        return int(float(data['format']['duration']))
    except Exception:
        return 0

def build_caption(movie):
    rating_str = f"{movie.rating} ⭐" if movie.rating else "—"
    caption = (
        f"🎬 <b>{movie.title}</b>\n\n"
        f"📝 {movie.description}\n\n"
        f"🌍 <b>Mamlakat:</b> {movie.country}\n"
        f"📅 <b>Yil:</b> {movie.year}\n"
    )
    if movie.genre:
        caption += f"🎭 <b>Janr:</b> {movie.genre}\n"
    caption += f"⭐ <b>Reyting:</b> {rating_str}\n"
    caption += f"🔑 <b>Kod:</b> <code>{movie.code}</code>\n"
    caption += f"\n🤖 {BOT_USERNAME}"
    return caption


# ─── Movie sender ─────────────────────────────────────────────────────

async def send_movie(client, message, movie):
    caption = build_caption(movie)

    # 1) file_id — 1 soniyada ⚡
    if movie.file_id:
        try:
            await client.send_video(message.chat.id, video=movie.file_id, caption=caption)
            return
        except Exception as e:
            logger.error(f"file_id xato: {e}")
            await save_file_id(movie.id, '')

    # 2) video_file — birinchi marta yuklash
    if movie.video_file:
        vpath = movie.video_file.path
        if os.path.exists(vpath):
            size_mb = os.path.getsize(vpath) / (1024 * 1024)
            logger.info(f"Video: {size_mb:.1f} MB yuborilmoqda...")
            try:
                wait_msg = await message.reply("⏳ Kino yuklanmoqda, biroz kuting...")
                duration = get_video_duration(vpath)
                sent = await client.send_video(
                    message.chat.id,
                    video=vpath,
                    caption=caption,
                    duration=duration,
                    progress=lambda c, t: logger.info(f"Upload: {c/t*100:.1f}%")
                )
                await wait_msg.delete()
                if sent and sent.video:
                    await save_file_id(movie.id, sent.video.file_id)
                    logger.info("✅ file_id saqlandi — endi tez keladi!")
                return
            except Exception as e:
                logger.error(f"video_file xato: {e}")
                try:
                    await wait_msg.delete()
                except Exception:
                    pass

    # 3) Faqat caption
    await message.reply(caption)
    if movie.video_url:
        await message.reply(f"🎬 <a href='{movie.video_url}'>Kinoni onlayn ko'rish</a>")


# ─── /start ───────────────────────────────────────────────────────────

@app.on_message(filters.command("start"))
async def start_handler(client, message: Message):
    user = message.from_user
    await save_user(user.id, user.username or '', user.full_name or '')

    channels = await get_active_channels()
    not_sub = await check_subscriptions(client, user.id, channels)
    if not_sub:
        await message.reply(
            "❌ <b>Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:</b>\n\n"
            "Obuna bo'lgach ✅ <b>Tekshirish</b> tugmasini bosing.",
            reply_markup=build_keyboard(not_sub)
        )
        return

    args = message.text.split()
    if len(args) > 1:
        movie = await get_movie_by_code(args[1])
        if movie:
            await send_movie(client, message, movie)
            return

    await message.reply(
        f"👋 Salom, <b>{user.first_name}</b>!\n\n"
        "🎬 <b>Kino Botga xush kelibsiz!</b>\n\n"
        "Kino kodini yuboring va kinoni tomosha qiling.\n"
        f"Masalan: <code>102</code>\n\n"
        f"🤖 {BOT_USERNAME}"
    )


# ─── /stats — faqat adminlar ──────────────────────────────────────────

@app.on_message(filters.command("stats"))
async def stats_handler(client, message: Message):
    if not is_admin(message.from_user.id):
        return
    count = await get_users_count()
    await message.reply(
        f"📊 <b>Bot statistikasi:</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{count}</b>"
    )


# ─── /broadcast — faqat adminlar ─────────────────────────────────────

@app.on_message(filters.command("broadcast"))
async def broadcast_handler(client, message: Message):
    if not is_admin(message.from_user.id):
        return

    # /broadcast dan keyin matn bo'lishi kerak
    if not message.reply_to_message and len(message.text.split('\n', 1)) < 2:
        await message.reply(
            "📢 <b>Broadcast yuborish:</b>\n\n"
            "Usul 1: Xabarga reply qilib /broadcast yozing\n"
            "Usul 2: /broadcast\nXabar matni shu yerga"
        )
        return

    user_ids = await get_all_user_ids()
    total = len(user_ids)

    status_msg = await message.reply(f"📤 Broadcast boshlandi...\n👥 Jami: {total} ta user")

    success = 0
    failed = 0

    for uid in user_ids:
        try:
            if message.reply_to_message:
                # Reply qilingan xabarni forward qilish
                await message.reply_to_message.forward(uid)
            else:
                # /broadcast dan keyingi matn
                text = message.text.split('\n', 1)[1] if '\n' in message.text else ''
                if text:
                    await client.send_message(uid, text)
            success += 1
        except Exception as e:
            failed += 1
            err = str(e).lower()
            if 'blocked' in err or 'deactivated' in err or 'not found' in err:
                await mark_user_blocked(uid)
        
        # Har 50 ta userdan keyin status yangilash
        if (success + failed) % 50 == 0:
            try:
                await status_msg.edit(
                    f"📤 Yuborilmoqda...\n"
                    f"✅ Muvaffaqiyatli: {success}\n"
                    f"❌ Xato: {failed}\n"
                    f"📊 Jami: {success + failed}/{total}"
                )
            except Exception:
                pass
        
        # Spam bo'lmasligi uchun kichik pauza
        await asyncio.sleep(0.05)

    await status_msg.edit(
        f"✅ <b>Broadcast tugadi!</b>\n\n"
        f"✅ Muvaffaqiyatli: <b>{success}</b>\n"
        f"❌ Xato/Bloklangan: <b>{failed}</b>\n"
        f"👥 Jami: <b>{total}</b>"
    )


# ─── Text xabarlar ────────────────────────────────────────────────────

@app.on_message(filters.text & ~filters.command(["start", "stats", "broadcast"]))
async def message_handler(client, message: Message):
    user = message.from_user
    text = message.text.strip()

    channels = await get_active_channels()
    not_sub = await check_subscriptions(client, user.id, channels)
    if not_sub:
        await message.reply(
            "❌ <b>Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:</b>\n\n"
            "Obuna bo'lgach ✅ <b>Tekshirish</b> tugmasini bosing.",
            reply_markup=build_keyboard(not_sub)
        )
        return

    movie = await get_movie_by_code(text)
    if movie:
        await send_movie(client, message, movie)
    else:
        await message.reply(
            f"🔍 <b>{text}</b> kodli kino topilmadi.\n\n"
            "Iltimos, to'g'ri kodni kiriting."
        )


# ─── Obuna tekshirish callback ────────────────────────────────────────

@app.on_callback_query(filters.regex("^check_sub$"))
async def check_sub_callback(client, callback: CallbackQuery):
    user = callback.from_user
    channels = await get_active_channels()
    not_sub = await check_subscriptions(client, user.id, channels)

    if not_sub:
        await callback.edit_message_text(
            "❌ <b>Hali barcha kanallarga obuna bo'lmadingiz!</b>\n\n"
            "Quyidagi kanallarga obuna bo'lib, qayta tekshiring:",
            reply_markup=build_keyboard(not_sub)
        )
    else:
        await callback.edit_message_text(
            "✅ <b>Rahmat! Barcha kanallarga obuna bo'ldingiz.</b>\n\n"
            f"Endi kino kodini yuboring. Masalan: <code>102</code>"
        )


# ─── Admin: video → file_id ───────────────────────────────────────────

@app.on_message(filters.video | filters.document)
async def file_id_handler(client, message: Message):
    if message.video:
        fid = message.video.file_id
    elif message.document:
        fid = message.document.file_id
    else:
        return
    await message.reply(
        f"✅ <b>file_id:</b>\n\n<code>{fid}</code>\n\n"
        f"📋 Admindan <b>Movie → file_id</b> ga yozing."
    )


# ─── Run ──────────────────────────────────────────────────────────────

if __name__ == '__main__':
    logger.info("🤖 Kino Bot ishga tushdi...")
    app.run()