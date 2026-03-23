from django.db import models


class RequiredChannel(models.Model):
    name = models.CharField(max_length=100, verbose_name="Kanal nomi")
    channel_id = models.CharField(max_length=50, verbose_name="Kanal ID (@username yoki -100...)")
    channel_url = models.URLField(verbose_name="Kanal linki")
    is_active = models.BooleanField(default=True, verbose_name="Faol")

    class Meta:
        verbose_name = "Majburiy kanal"
        verbose_name_plural = "Majburiy kanallar"

    def __str__(self):
        return self.name


class Movie(models.Model):
    code = models.CharField(max_length=20, unique=True, verbose_name="Kino kodi")
    title = models.CharField(max_length=200, verbose_name="Kino nomi")
    description = models.TextField(verbose_name="Tavsif")
    country = models.CharField(max_length=100, verbose_name="Mamlakat")
    year = models.IntegerField(verbose_name="Yil")
    genre = models.CharField(max_length=100, verbose_name="Janr", blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=1, verbose_name="Reyting", null=True, blank=True)
    poster = models.ImageField(upload_to='posters/', verbose_name="Poster", null=True, blank=True)
    file_id = models.CharField(max_length=500, verbose_name="Telegram file_id (video)", blank=True)
    video_url = models.URLField(verbose_name="Video URL (ixtiyoriy)", blank=True)
    video_file = models.FileField(upload_to='videos/', verbose_name="Video fayl", null=True, blank=True)
    is_active = models.BooleanField(default=True, verbose_name="Faol")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Kino"
        verbose_name_plural = "Kinolar"
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.code}] {self.title} ({self.year})"


class BotUser(models.Model):
    telegram_id = models.BigIntegerField(unique=True, verbose_name="Telegram ID")
    username = models.CharField(max_length=100, blank=True, verbose_name="Username")
    full_name = models.CharField(max_length=200, blank=True, verbose_name="To'liq ism")
    photo_url = models.URLField(blank=True, verbose_name="Profil rasmi URL")
    joined_at = models.DateTimeField(auto_now_add=True)
    is_blocked = models.BooleanField(default=False)
 
    class Meta:
        verbose_name = "Bot foydalanuvchisi"
        verbose_name_plural = "Bot foydalanuvchilari"
 
    def __str__(self):
        return f"{self.full_name} ({self.telegram_id})"
 


class Broadcast(models.Model):
    MEDIA_TYPE_CHOICES = [
        ('none', 'Faqat matn'),
        ('photo', 'Rasm'),
        ('video', 'Video'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Kutilmoqda'),
        ('sending', 'Yuborilmoqda'),
        ('done', 'Tugadi'),
        ('failed', 'Xato'),
    ]

    title = models.CharField(max_length=200, verbose_name="Nomi (admin uchun)")
    media_type = models.CharField(max_length=10, choices=MEDIA_TYPE_CHOICES, default='none', verbose_name="Media turi")
    image = models.ImageField(upload_to='broadcasts/', null=True, blank=True, verbose_name="Rasm")
    video = models.FileField(upload_to='broadcasts/', null=True, blank=True, verbose_name="Video")
    media_file_id = models.CharField(max_length=500, blank=True, verbose_name="Telegram file_id (avtomatik)")
    text = models.TextField(verbose_name="Matn (HTML qo'llab-quvvatlanadi)")
    button_text = models.CharField(max_length=100, blank=True, verbose_name="Tugma matni (ixtiyoriy)")
    button_url = models.URLField(blank=True, verbose_name="Tugma linki (ixtiyoriy)")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending', verbose_name="Holat")
    sent_count = models.IntegerField(default=0, verbose_name="Yuborildi")
    failed_count = models.IntegerField(default=0, verbose_name="Xato")
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True, verbose_name="Yuborilgan vaqt")

    class Meta:
        verbose_name = "Reklama / Broadcast"
        verbose_name_plural = "Reklamalar / Broadcastlar"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} — {self.get_status_display()}"
    
# models.py ning OXIRIGA qo'shing:

class PendingUserAdd(models.Model):
    """Admin panel orqali user qo'shish uchun navbat"""
    identifier = models.CharField(max_length=100, verbose_name="ID yoki @username")
    is_processed = models.BooleanField(default=False)
    result = models.TextField(blank=True, verbose_name="Natija")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Qo'shilishi kutilayotgan user"
        verbose_name_plural = "Qo'shilishi kutilayotgan userlar"

    def __str__(self):
        return f"{self.identifier} ({'bajarildi' if self.is_processed else 'kutilmoqda'})"