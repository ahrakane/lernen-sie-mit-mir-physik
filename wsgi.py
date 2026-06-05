# نقطة تشغيل إنتاجية لـ Gunicorn أو أي خادم WSGI
from app import app, init_db

init_db()
