# Telegram bot image (works on x86_64 and ARM, e.g. Oracle Ampere)
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot/ ./bot/
# Config comes from environment variables (docker compose env_file), never baked into the image
CMD ["python", "bot/bot.py"]
