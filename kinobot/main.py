from dotenv import load_dotenv
load_dotenv()

import asyncio
import sys

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import os
import django

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

import logging
import json
import subprocess
from datetime import datetime, timezone as tz
from pyrogram import Client, filters, idle
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from pyrogram.errors import FloodWait, UserDeactivated, InputUserDeactivated, PeerIdInvalid
from asgiref.sync import sync_to_async
from kinobot.models import Movie, RequiredChannel, BotUser, Broadcast

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

API_ID    = int(os.getenv('API_ID', '0'))
API_HASH  = os.getenv('API_HASH', '')
BOT_TOKEN = os.getenv('BOT_TOKEN', '')
BOT_USERNAME = "@kinoboxuzb_bot"
ADMIN_IDS = list(map(int, os.getenv('ADMIN_IDS', '').split(','))) if os.getenv('ADMIN_IDS') else []

app = Client("kinobot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)


# ════════════════════════════════════════════════════════════
#  DB HELPERS
# ════════════════════════════════════════════════════════════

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
def save_user(telegram_id, username, full_name, photo_url=''):
    """User bazaga saqlash yoki yangilash — profil rasmi bilan"""
    obj, created = BotUser.objects.get_or_create(
        telegram_id=telegram_id,
        defaults={
            'username': username or '',
            'full_name': full_name or '',
            'photo_url': photo_url or '',
        }
    )
    if not created:
        changed = False
        if username and obj.username != username:
            obj.username = username
            changed = True
        if full_name and obj.full_name != full_name:
            obj.full_name = full_name
            changed = True
        if photo_url and obj.photo_url != photo_url:
            obj.photo_url = photo_url
            changed = True
        if changed:
            obj.save()


@sync_to_async
def add_or_update_user(telegram_id, username, full_name, photo_url=''):
    """Admin tomonidan qo'shilayotgan user"""
    _, created = BotUser.objects.update_or_create(
        telegram_id=telegram_id,
        defaults={
            'username': username or '',
            'full_name': full_name or '',
            'photo_url': photo_url or '',
            'is_blocked': False,
        }
    )
    return created


@sync_to_async
def save_file_id(movie_id, file_id):
    Movie.objects.filter(id=movie_id).update(file_id=file_id)


@sync_to_async
def get_all_user_ids():
    return list(BotUser.objects.filter(is_blocked=False).values_list('telegram_id', flat=True))


@sync_to_async
def get_users_count():
    return BotUser.objects.filter(is_blocked=False).count()


@sync_to_async
def mark_blocked(telegram_id):
    BotUser.objects.filter(telegram_id=telegram_id).update(is_blocked=True)


# ── Broadcast DB helpers ──────────────────────────────────

@sync_to_async
def get_pending_broadcast():
    try:
        return Broadcast.objects.filter(status='pending').order_by('created_at').first()
    except Exception:
        return None


@sync_to_async
def set_broadcast_sending(bid):
    Broadcast.objects.filter(pk=bid).update(status='sending', sent_count=0, failed_count=0)


@sync_to_async
def set_broadcast_done(bid, success, failed):
    Broadcast.objects.filter(pk=bid).update(
        status='done',
        sent_count=success,
        failed_count=failed,
        sent_at=datetime.now(tz.utc)
    )


@sync_to_async
def update_broadcast_counts(bid, success, failed):
    Broadcast.objects.filter(pk=bid).update(sent_count=success, failed_count=failed)


@sync_to_async
def save_broadcast_fid(bid, fid):
    Broadcast.objects.filter(pk=bid).update(media_file_id=fid)


# ── PendingUserAdd DB helpers ─────────────────────────────

@sync_to_async
def get_pending_users():
    from kinobot.models import PendingUserAdd
    return list(PendingUserAdd.objects.filter(is_processed=False).order_by('created_at'))


@sync_to_async
def mark_pending_done(pid, result):
    from kinobot.models import PendingUserAdd
    PendingUserAdd.objects.filter(pk=pid).update(is_processed=True, result=result)


# ════════════════════════════════════════════════════════════
#  UTILITY FUNKSIYALAR
# ════════════════════════════════════════════════════════════

def is_admin(user_id):
    return user_id in ADMIN_IDS


def get_video_duration(path):
    """ffprobe orqali video davomiyligini sekund bilan qaytaradi"""
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_format', path],
            capture_output=True, text=True, timeout=10
        )
        data = json.loads(result.stdout)
        return int(float(data['format']['duration']))
    except Exception:
        return 0


async def get_user_photo_url(client, user_id):
    """Userning so'nggi profil rasmini URL sifatida qaytaradi"""
    try:
        photos = await client.get_profile_photos(user_id, limit=1)
        if photos.total > 0:
            file = await client.get_file(photos[0].file_id)
            return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file.file_path}"
    except Exception:
        pass
    return ''


def build_caption(movie):
    """Kino uchun caption matni"""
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


async def check_subscriptions(client, user_id, channels):
    """Userning barcha majburiy kanallarga obuna bo'lganini tekshiradi"""
    not_subscribed = []
    for ch in channels:
        try:
            member = await client.get_chat_member(ch.channel_id, user_id)
            if member.status.name in ['LEFT', 'BANNED', 'RESTRICTED']:
                not_subscribed.append(ch)
        except Exception:
            not_subscribed.append(ch)
    return not_subscribed


def build_sub_keyboard(channels):
    """Majburiy kanallar uchun inline keyboard"""
    buttons = []
    for i, ch in enumerate(channels, 1):
        buttons.append([InlineKeyboardButton(f"📢 {i} - {ch.name}", url=ch.channel_url)])
    buttons.append([InlineKeyboardButton("✅ Tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(buttons)


# ════════════════════════════════════════════════════════════
#  KINO YUBORISH
# ════════════════════════════════════════════════════════════

async def send_movie(client, message, movie):
    caption = build_caption(movie)

    # 1) file_id — Telegram serverida bor, 1 soniyada keladi ⚡
    if movie.file_id:
        try:
            await client.send_video(message.chat.id, video=movie.file_id, caption=caption)
            return
        except Exception as e:
            logger.error(f"file_id xato: {e}")
            await save_file_id(movie.id, '')   # eskirgan file_id ni tozalash

    # 2) video_file — serverdan yuklash (birinchi marta)
    if movie.video_file:
        vpath = movie.video_file.path
        if os.path.exists(vpath):
            size_mb = os.path.getsize(vpath) / (1024 * 1024)
            logger.info(f"Video yuborilmoqda: {size_mb:.1f} MB")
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
                # file_id saqlash — keyingi userlar 1 soniyada oladi
                if sent and sent.video:
                    await save_file_id(movie.id, sent.video.file_id)
                    logger.info("✅ file_id saqlandi!")
                return
            except Exception as e:
                logger.error(f"video_file xato: {e}")
                try:
                    await wait_msg.delete()
                except Exception:
                    pass

    # 3) Faqat matn + url
    await message.reply(caption)
    if movie.video_url:
        await message.reply(f"🎬 <a href='{movie.video_url}'>Kinoni onlayn ko'rish</a>")


# ════════════════════════════════════════════════════════════
#  BROADCAST
# ════════════════════════════════════════════════════════════

async def do_broadcast(client, broadcast):
    """Admindan qo'shilgan broadcastni barcha userlarga yuboradi"""
    user_ids = await get_all_user_ids()
    total = len(user_ids)
    logger.info(f"📢 Broadcast: '{broadcast.title}' → {total} user")
    await set_broadcast_sending(broadcast.id)

    # Tugma (ixtiyoriy)
    keyboard = None
    if broadcast.button_text and broadcast.button_url:
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton(broadcast.button_text, url=broadcast.button_url)
        ]])

    saved_fid = broadcast.media_file_id or None
    success = 0
    failed = 0

    for uid in user_ids:
        try:
            if broadcast.media_type == 'photo':
                if saved_fid:
                    await client.send_photo(uid, photo=saved_fid, caption=broadcast.text, reply_markup=keyboard)
                elif broadcast.image:
                    sent = await client.send_photo(uid, photo=broadcast.image.path, caption=broadcast.text, reply_markup=keyboard)
                    if not saved_fid and sent and sent.photo:
                        saved_fid = sent.photo.file_id
                        await save_broadcast_fid(broadcast.id, saved_fid)
                else:
                    await client.send_message(uid, broadcast.text, reply_markup=keyboard)

            elif broadcast.media_type == 'video':
                if saved_fid:
                    await client.send_video(uid, video=saved_fid, caption=broadcast.text, reply_markup=keyboard)
                elif broadcast.video:
                    sent = await client.send_video(uid, video=broadcast.video.path, caption=broadcast.text, reply_markup=keyboard)
                    if not saved_fid and sent and sent.video:
                        saved_fid = sent.video.file_id
                        await save_broadcast_fid(broadcast.id, saved_fid)
                else:
                    await client.send_message(uid, broadcast.text, reply_markup=keyboard)

            else:
                # Faqat matn
                await client.send_message(uid, broadcast.text, reply_markup=keyboard)

            success += 1

        except FloodWait as e:
            logger.warning(f"FloodWait: {e.value}s")
            await asyncio.sleep(e.value + 1)
            try:
                await client.send_message(uid, broadcast.text, reply_markup=keyboard)
                success += 1
            except Exception:
                failed += 1

        except (UserDeactivated, InputUserDeactivated, PeerIdInvalid):
            failed += 1
            await mark_blocked(uid)

        except Exception as e:
            logger.error(f"Broadcast uid={uid}: {e}")
            failed += 1

        # Har 20 ta userda DB yangilash
        if (success + failed) % 20 == 0:
            await update_broadcast_counts(broadcast.id, success, failed)
            logger.info(f"Progress: {success+failed}/{total} ✅{success} ❌{failed}")

        await asyncio.sleep(0.05)

    await set_broadcast_done(broadcast.id, success, failed)
    logger.info(f"✅ Broadcast tugadi: ✅{success} ❌{failed} / {total}")


async def broadcast_polling(client):
    """Har 3 soniyada yangi broadcast bormi tekshiradi"""
    logger.info("📡 Broadcast polling ishga tushdi")
    while True:
        try:
            broadcast = await get_pending_broadcast()
            if broadcast:
                logger.info(f"📢 Yangi broadcast: '{broadcast.title}'")
                await do_broadcast(client, broadcast)
        except Exception as e:
            logger.error(f"Broadcast polling xato: {e}")
        await asyncio.sleep(3)


# ════════════════════════════════════════════════════════════
#  PENDING USER POLLING (admindan qo'shilgan userlar)
# ════════════════════════════════════════════════════════════

async def process_pending_user(client, pending):
    """Bitta pending userni qayta ishlash"""
    identifier = pending.identifier.strip()

    # Identifier turini aniqlash
    if identifier.startswith('@'):
        identifier_parsed = identifier
    else:
        try:
            identifier_parsed = int(identifier)
        except ValueError:
            await mark_pending_done(pending.id, f"❌ Noto'g'ri format: '{identifier}'")
            return

    # Telegram dan user ma'lumotlarini olish
    user_info = None
    try:
        user = await client.get_users(identifier_parsed)
        photo_url = await get_user_photo_url(client, user.id)
        user_info = {
            'id': user.id,
            'username': user.username or '',
            'full_name': f"{user.first_name or ''} {user.last_name or ''}".strip(),
            'first_name': user.first_name or '',
            'photo_url': photo_url,
        }
    except Exception as e:
        logger.warning(f"get_users xato ({identifier}): {e}")

    if user_info:
        # Bazaga saqlash
        created = await add_or_update_user(
            user_info['id'],
            user_info['username'],
            user_info['full_name'],
            user_info['photo_url']
        )
        # Botga xush kelibsiz xabari yuborish
        try:
            await client.send_message(
                user_info['id'],
                f"👋 Salom, <b>{user_info['first_name']}</b>!\n\n"
                "🎬 <b>Kino Botga xush kelibsiz!</b>\n\n"
                f"Kino kodini yuboring. Masalan: <code>102</code>\n\n"
                f"🤖 {BOT_USERNAME}"
            )
            result = (
                f"✅ {'Yangi' if created else 'Yangilandi'}: "
                f"{user_info['full_name']} (ID={user_info['id']}), xabar yuborildi"
            )
        except Exception as e:
            result = (
                f"⚠️ {'Yangi' if created else 'Yangilandi'}: "
                f"{user_info['full_name']} (ID={user_info['id']}), xabar yuborilmadi: {e}"
            )
        await mark_pending_done(pending.id, result)
        logger.info(f"👤 {result}")
        return

    # User topilmadi — agar ID bo'lsa, baribir urinib ko'rish
    if isinstance(identifier_parsed, int):
        uid = identifier_parsed
        await add_or_update_user(uid, '', '', '')
        try:
            await client.send_message(
                uid,
                f"👋 Salom!\n\n"
                "🎬 <b>Kino Botga xush kelibsiz!</b>\n\n"
                f"Kino kodini yuboring. Masalan: <code>102</code>\n\n"
                f"🤖 {BOT_USERNAME}"
            )
            result = f"✅ ID={uid} saqlandi, xabar yuborildi"
        except Exception as e:
            result = f"⚠️ ID={uid} saqlandi, lekin xabar yuborilmadi: {e}"
        await mark_pending_done(pending.id, result)
        logger.info(f"👤 {result}")
    else:
        # @username bilan topilmadi
        result = f"❌ '{identifier}' topilmadi — user botni hech qachon ishlatmagan bo'lishi mumkin"
        await mark_pending_done(pending.id, result)
        logger.warning(f"👤 {result}")


async def pending_user_polling(client):
    """Har 3 soniyada admindan qo'shilgan userlarni tekshiradi"""
    logger.info("👤 User add polling ishga tushdi")
    while True:
        try:
            pendings = await get_pending_users()
            for p in pendings:
                await process_pending_user(client, p)
        except Exception as e:
            logger.error(f"User polling xato: {e}")
        await asyncio.sleep(3)


# ════════════════════════════════════════════════════════════
#  TELEGRAM HANDLERS
# ════════════════════════════════════════════════════════════

@app.on_message(filters.command("start"))
async def start_handler(client, message: Message):
    user = message.from_user

    # Profil rasmi + user saqlash
    photo_url = await get_user_photo_url(client, user.id)
    await save_user(user.id, user.username or '', user.full_name or '', photo_url)

    # Majburiy kanal tekshiruvi
    channels = await get_active_channels()
    not_sub = await check_subscriptions(client, user.id, channels)
    if not_sub:
        await message.reply(
            "❌ <b>Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:</b>\n\n"
            "Obuna bo'lgach ✅ <b>Tekshirish</b> tugmasini bosing.",
            reply_markup=build_sub_keyboard(not_sub)
        )
        return

    # Deep link: /start 102
    args = message.text.split()
    if len(args) > 1:
        movie = await get_movie_by_code(args[1])
        if movie:
            await send_movie(client, message, movie)
            return

    await message.reply(
        f"👋 Salom, <b>{user.first_name}</b>!\n\n"
        "🎬 <b>Kino Botga xush kelibsiz!</b>\n\n"
        f"Kino kodini yuboring. Masalan: <code>102</code>\n\n"
        f"🤖 {BOT_USERNAME}"
    )


@app.on_message(filters.command("stats"))
async def stats_handler(client, message: Message):
    """Admin uchun: foydalanuvchilar soni"""
    if not is_admin(message.from_user.id):
        return
    count = await get_users_count()
    await message.reply(f"📊 Faol foydalanuvchilar: <b>{count}</b>")


@app.on_message(filters.command("broadcast"))
async def broadcast_cmd(client, message: Message):
    """Admin uchun: bot orqali tezkor broadcast"""
    if not is_admin(message.from_user.id):
        return
    if not message.reply_to_message and '\n' not in message.text:
        await message.reply(
            "📢 <b>Broadcast yuborish:</b>\n\n"
            "Usul 1 — xabarga reply qilib:\n<code>/broadcast</code>\n\n"
            "Usul 2 — matn bilan:\n<code>/broadcast\nXabar matni</code>\n\n"
            "💡 Rasm/video bilan broadcast uchun Admin paneldan foydalaning!"
        )
        return

    user_ids = await get_all_user_ids()
    total = len(user_ids)
    st = await message.reply(f"📤 Broadcast boshlandi... 👥 {total} ta user")

    success = 0
    failed = 0

    for uid in user_ids:
        try:
            if message.reply_to_message:
                await message.reply_to_message.forward(uid)
            else:
                text = message.text.split('\n', 1)[1]
                await client.send_message(uid, text)
            success += 1

        except FloodWait as e:
            await asyncio.sleep(e.value + 1)
            try:
                if message.reply_to_message:
                    await message.reply_to_message.forward(uid)
                else:
                    await client.send_message(uid, message.text.split('\n', 1)[1])
                success += 1
            except Exception:
                failed += 1

        except (UserDeactivated, InputUserDeactivated, PeerIdInvalid):
            failed += 1
            await mark_blocked(uid)

        except Exception:
            failed += 1

        if (success + failed) % 50 == 0:
            try:
                await st.edit(f"📤 {success+failed}/{total} ✅{success} ❌{failed}")
            except Exception:
                pass
        await asyncio.sleep(0.05)

    await st.edit(
        f"✅ <b>Broadcast tugadi!</b>\n\n"
        f"✅ Yuborildi: <b>{success}</b>\n"
        f"❌ Xato: <b>{failed}</b>\n"
        f"👥 Jami: <b>{total}</b>"
    )


@app.on_callback_query(filters.regex("^check_sub$"))
async def check_sub_callback(client, callback: CallbackQuery):
    """Majburiy kanal obuna tekshirish"""
    user = callback.from_user
    channels = await get_active_channels()
    not_sub = await check_subscriptions(client, user.id, channels)

    if not_sub:
        await callback.edit_message_text(
            "❌ <b>Hali barcha kanallarga obuna bo'lmadingiz!</b>\n\n"
            "Quyidagi kanallarga obuna bo'lib, qayta tekshiring:",
            reply_markup=build_sub_keyboard(not_sub)
        )
    else:
        await callback.edit_message_text(
            "✅ <b>Rahmat! Barcha kanallarga obuna bo'ldingiz.</b>\n\n"
            f"Endi kino kodini yuboring. Masalan: <code>102</code>"
        )


@app.on_message(filters.text & ~filters.command(["start", "stats", "broadcast"]))
async def message_handler(client, message: Message):
    """Kino kodi orqali kino qidirish"""
    user = message.from_user
    text = message.text.strip()

    # Majburiy kanal tekshiruvi
    channels = await get_active_channels()
    not_sub = await check_subscriptions(client, user.id, channels)
    if not_sub:
        await message.reply(
            "❌ <b>Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:</b>\n\n"
            "Obuna bo'lgach ✅ <b>Tekshirish</b> tugmasini bosing.",
            reply_markup=build_sub_keyboard(not_sub)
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


@app.on_message(filters.video | filters.document)
async def file_id_handler(client, message: Message):
    """Admin uchun: video/document yuborib file_id olish"""
    if message.video:
        fid = message.video.file_id
    elif message.document:
        fid = message.document.file_id
    else:
        return
    await message.reply(
        f"✅ <b>file_id:</b>\n\n"
        f"<code>{fid}</code>\n\n"
        f"📋 Admindan <b>Movie → file_id</b> ga yozing."
    )


# ════════════════════════════════════════════════════════════
#  ISHGA TUSHIRISH
# ════════════════════════════════════════════════════════════

async def run():
    await app.start()
    logger.info("🤖 Kino Bot ishga tushdi!")
    logger.info(f"👑 Adminlar: {ADMIN_IDS}")

    # Parallel polling lar
    asyncio.ensure_future(broadcast_polling(app))     # Broadcast yuborish
    asyncio.ensure_future(pending_user_polling(app))  # Admin qo'shgan userlar

    await idle()
    await app.stop()
    logger.info("🔴 Bot to'xtatildi.")


if __name__ == '__main__':
    asyncio.get_event_loop().run_until_complete(run())