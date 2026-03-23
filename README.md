# Railway.app ga Deploy qilish

## 1. GitHub ga yuklash

```bash
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/USERNAME/REPO_NAME.git
git push -u origin main
```

## 2. Railway.app da project yaratish

1. https://railway.app ga kir (GitHub bilan login)
2. "New Project" → "Deploy from GitHub repo"
3. Reponi tanlash

## 3. Environment Variables qo'shish

Railway dashboard → Variables:

```
BOT_TOKEN=8641732510:AAE...
API_ID=22577195
API_HASH=9bd993365c8a88b717b4451f1ab9d896
ADMIN_IDS=5690099705
SECRET_KEY=django-super-secret-key-change-this
DEBUG=False
```

## 4. railway.json dagi startCommand

```json
{
  "deploy": {
    "startCommand": "bash start.sh"
  }
}
```

## 5. PostgreSQL qo'shish (ixtiyoriy)

Railway dashboard → "+ New" → "Database" → "PostgreSQL"
DATABASE_URL avtomatik qo'shiladi

## Papka strukturasi:

```
movie bot/
├── config/
│   ├── settings.py    ← production sozlamalar qo'shing
│   └── urls.py
├── kinobot/
│   ├── main.py
│   ├── models.py
│   └── admin.py
├── manage.py
├── requirements.txt   ← yangi
├── Procfile           ← yangi
├── runtime.txt        ← yangi
├── railway.json       ← yangi
├── start.sh           ← yangi
└── .env               ← GitHub ga YUKLAMAYIN!
```

## .gitignore fayli yarating:

```
.env
*.session
__pycache__/
*.pyc
db.sqlite3
media/
staticfiles/
```