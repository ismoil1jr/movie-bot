from django.contrib import admin
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.contrib import messages
from django.http import HttpResponseRedirect, HttpResponse
from django.urls import path
from .models import Movie, RequiredChannel, BotUser, Broadcast


def get_avatar_html(obj, size=36):
    """User uchun avatar HTML — rasm bo'lsa ko'rsatadi, bo'lmasa rangli harf"""
    font_size = size // 2
    tid = obj.telegram_id if obj and obj.telegram_id else 0
    colors = ['#e74c3c', '#3498db', '#2ecc71', '#9b59b6', '#f39c12', '#1abc9c', '#e67e22']
    color = colors[int(tid) % len(colors)] if tid else '#555'
    initial = (
        (obj.full_name[:1] if obj and obj.full_name else '') or
        (obj.username[:1] if obj and obj.username else '') or '?'
    ).upper()

    fallback = (
        f'<div style="width:{size}px;height:{size}px;border-radius:50%;background:{color};'
        f'display:flex;align-items:center;justify-content:center;'
        f'color:white;font-weight:bold;font-size:{font_size}px;">{initial}</div>'
    )

    if obj and obj.photo_url:
        return (
            f'<img src="{obj.photo_url}" '
            f'style="width:{size}px;height:{size}px;border-radius:50%;object-fit:cover;" '
            f'onerror="this.replaceWith(document.createRange().createContextualFragment(\'{fallback}\'))">'
        )
    return fallback


# ─── BotUser ──────────────────────────────────────────────────────────

@admin.register(BotUser)
class BotUserAdmin(admin.ModelAdmin):
    list_display = ['telegram_id', 'avatar_preview', 'full_name', 'username_link', 'joined_at', 'is_blocked']
    list_filter = ['is_blocked', 'joined_at']
    search_fields = ['telegram_id', 'username', 'full_name']
    readonly_fields = ['joined_at', 'avatar_preview_large']
    list_per_page = 30
    actions = ['block_users', 'unblock_users']

    fieldsets = (
        ("👤 Ma'lumotlar", {
            'fields': ('telegram_id', 'full_name', 'username', 'photo_url', 'avatar_preview_large', 'is_blocked', 'joined_at')
        }),
    )

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path('add-user/', self.admin_site.admin_view(self.add_user_view), name='botuser-add-user'),
        ]
        return custom + urls

    def add_user_view(self, request):
        from django.middleware.csrf import get_token
        csrf = get_token(request)
        error = ''

        if request.method == 'POST':
            identifier = request.POST.get('identifier', '').strip()
            if identifier:
                from kinobot.models import PendingUserAdd
                PendingUserAdd.objects.create(identifier=identifier)
                messages.success(
                    request,
                    f'✅ "{identifier}" navbatga qoyildi! Bot 3 soniya ichida topib qoshadi.'
                )
                return HttpResponseRedirect('/admin/kinobot/botuser/')
            error = '<p style="color:#e74c3c;margin:0 0 16px;">❌ ID yoki username kiriting!</p>'

        html = f"""<!DOCTYPE html>
<html lang="uz">
<head>
<title>User qo'shish</title>
<link rel="stylesheet" href="/static/admin/css/base.css">
<style>
  body {{ font-family: sans-serif; background: #121212; color: #eee; margin: 0; padding: 40px 20px; }}
  .box {{ max-width: 480px; margin: 0 auto; background: #1e1e2e; border-radius: 14px; padding: 36px; border: 1px solid #2a2a3e; }}
  h2 {{ margin: 0 0 6px; font-size: 22px; }}
  .sub {{ color: #777; font-size: 13px; margin: 0 0 24px; }}
  .info {{ background: #12122a; border-left: 3px solid #3498db; border-radius: 6px;
           padding: 12px 16px; margin-bottom: 24px; font-size: 13px; color: #aaa; line-height: 1.8; }}
  label {{ display: block; color: #aaa; font-size: 13px; margin-bottom: 6px; }}
  input {{ width: 100%; padding: 11px 14px; font-size: 15px; border-radius: 8px;
    border: 1px solid #333; background: #12122a; color: #fff; box-sizing: border-box; margin-bottom: 6px; }}
  input:focus {{ outline: none; border-color: #3498db; }}
  .hint {{ color: #555; font-size: 12px; margin-bottom: 20px; }}
  .btn {{ width: 100%; background: #2ecc71; color: #fff; border: none; padding: 13px;
    border-radius: 8px; font-size: 15px; font-weight: bold; cursor: pointer; }}
  .btn:hover {{ background: #27ae60; }}
  .back {{ display: block; margin-top: 16px; color: #3498db; text-align: center; text-decoration: none; font-size: 14px; }}
</style>
</head>
<body>
<div class="box">
  <h2>👤 User qo'shish</h2>
  <p class="sub">Telegram ID yoki @username orqali botga qo'shing</p>
  {error}
  <div class="info">
    🤖 Bot avtomatik bajaradi:<br>
    ✅ Telegram dan ism va username oladi<br>
    ✅ Bazaga saqlaydi<br>
    ✅ Unga <b>Kino Botga xush kelibsiz!</b> xabari yuboradi
  </div>
  <form method="post">
    <input type="hidden" name="csrfmiddlewaretoken" value="{csrf}">
    <label>Telegram ID yoki @username:</label>
    <input type="text" name="identifier" placeholder="5690099705 yoki @erknvv_712" autofocus>
    <p class="hint">💡 ID olish: @userinfobot ga /start yuboring</p>
    <button type="submit" class="btn">➕ Qo'shish va xabar yuborish</button>
  </form>
  <a class="back" href="/admin/kinobot/botuser/">← Orqaga qaytish</a>
</div>
</body>
</html>"""
        return HttpResponse(html)

    @admin.display(description='Rasm')
    def avatar_preview(self, obj):
        return mark_safe(get_avatar_html(obj, size=36))

    @admin.display(description='Profil rasmi')
    def avatar_preview_large(self, obj):
        # Yangi user qo'shganda obj.telegram_id None bo'lishi mumkin
        if not obj or not obj.pk:
            return '—'
        return mark_safe(get_avatar_html(obj, size=80))

    @admin.display(description='Username')
    def username_link(self, obj):
        if obj.username:
            return format_html(
                '<a href="https://t.me/{u}" target="_blank">@{u}</a>',
                u=obj.username
            )
        return mark_safe('<span style="color:#555;">—</span>')

    @admin.action(description='🚫 Bloklash')
    def block_users(self, request, queryset):
        updated = queryset.update(is_blocked=True)
        self.message_user(request, f'{updated} ta user bloklandi.')

    @admin.action(description='✅ Blokdan chiqarish')
    def unblock_users(self, request, queryset):
        updated = queryset.update(is_blocked=False)
        self.message_user(request, f'{updated} ta user blokdan chiqarildi.')


# ─── Broadcast ────────────────────────────────────────────────────────

@admin.register(Broadcast)
class BroadcastAdmin(admin.ModelAdmin):
    list_display = ['title', 'media_type', 'status_badge', 'sent_count', 'failed_count', 'created_at', 'send_button']
    list_filter = ['status', 'media_type']
    readonly_fields = ['status', 'sent_count', 'failed_count', 'created_at', 'sent_at', 'media_file_id']
    list_per_page = 20

    fieldsets = (
        ('📢 Asosiy', {'fields': ('title', 'text')}),
        ('🖼️ Media (ixtiyoriy)', {'fields': ('media_type', 'image', 'video', 'media_file_id')}),
        ('🔗 Tugma (ixtiyoriy)', {'fields': ('button_text', 'button_url')}),
        ('📊 Holat', {'fields': ('status', 'sent_count', 'failed_count', 'created_at', 'sent_at')}),
    )

    @admin.display(description='Holat')
    def status_badge(self, obj):
        colors = {
            'pending': '#f39c12',
            'sending': '#3498db',
            'done':    '#2ecc71',
            'failed':  '#e74c3c',
        }
        color = colors.get(obj.status, '#aaa')
        return mark_safe(f'<b style="color:{color};">{obj.get_status_display()}</b>')

    @admin.display(description='Yuborish')
    def send_button(self, obj):
        if obj.status in ['pending', 'failed']:
            return format_html(
                '<a href="/admin/kinobot/broadcast/{pk}/send/" '
                'style="background:#2ecc71;color:white;padding:4px 14px;'
                'border-radius:5px;text-decoration:none;font-weight:bold;">▶ Yuborish</a>',
                pk=obj.pk
            )
        if obj.status == 'sending':
            return mark_safe('<b style="color:#3498db;">⏳ Yuborilmoqda...</b>')
        return mark_safe('<b style="color:#2ecc71;">✅ Tugadi</b>')

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path('<int:broadcast_id>/send/', self.admin_site.admin_view(self.send_view), name='send-broadcast'),
        ]
        return custom + urls

    def send_view(self, request, broadcast_id):
        broadcast = Broadcast.objects.get(pk=broadcast_id)
        if broadcast.status == 'sending':
            messages.warning(request, '⚠️ Allaqachon yuborilmoqda!')
        else:
            broadcast.status = 'pending'
            broadcast.sent_count = 0
            broadcast.failed_count = 0
            broadcast.sent_at = None
            broadcast.save()
            messages.success(request, f'✅ "{broadcast.title}" navbatga qoyildi!')
        return HttpResponseRedirect('/admin/kinobot/broadcast/')


# ─── Movie ────────────────────────────────────────────────────────────

@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ['code', 'poster_preview', 'title', 'country', 'year', 'genre', 'rating', 'video_status', 'is_active', 'created_at']
    list_filter = ['is_active', 'country', 'year', 'genre']
    search_fields = ['code', 'title', 'description', 'country']
    list_editable = ['is_active']
    readonly_fields = ['created_at', 'poster_preview_large', 'video_status']
    list_per_page = 20

    fieldsets = (
        ("🎬 Asosiy ma'lumot", {'fields': ('code', 'title', 'is_active')}),
        ('📝 Tafsilotlar', {'fields': ('description', 'country', 'year', 'genre', 'rating')}),
        ('🖼️ Poster', {'fields': ('poster', 'poster_preview_large')}),
        ('🎥 Video', {
            'fields': ('video_file', 'file_id', 'video_url'),
            'description': 'Ustuvorlik: 1) file_id  2) video_file  3) video_url',
        }),
        ('📅 Sana', {'fields': ('created_at',)}),
    )

    @admin.display(description='Poster')
    def poster_preview(self, obj):
        if obj.poster:
            return format_html(
                '<img src="{url}" style="width:50px;height:70px;object-fit:cover;border-radius:6px;" />',
                url=obj.poster.url
            )
        return mark_safe('<span style="color:#555;">—</span>')

    @admin.display(description="Poster ko'rinishi")
    def poster_preview_large(self, obj):
        if obj.poster:
            return format_html(
                '<img src="{url}" style="max-width:250px;border-radius:10px;" />',
                url=obj.poster.url
            )
        return '—'

    @admin.display(description='Video')
    def video_status(self, obj):
        if obj.file_id:
            return mark_safe('<b style="color:#2ecc71;">⚡ file_id</b>')
        if obj.video_file:
            return mark_safe('<b style="color:#3498db;">📁 Fayl</b>')
        if obj.video_url:
            return mark_safe('<b style="color:#f39c12;">🌐 URL</b>')
        return mark_safe('<b style="color:#e74c3c;">❌ Yoq</b>')


# ─── RequiredChannel ──────────────────────────────────────────────────

@admin.register(RequiredChannel)
class RequiredChannelAdmin(admin.ModelAdmin):
    list_display = ['name', 'channel_id', 'channel_link', 'is_active']
    list_editable = ['is_active']

    @admin.display(description='Kanal linki')
    def channel_link(self, obj):
        if obj.channel_url:
            return format_html(
                '<a href="{url}" target="_blank" style="color:#3498db;">🔗 Ochish</a>',
                url=obj.channel_url
            )
        return '—'