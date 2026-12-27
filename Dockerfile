FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BASE_URL="" \
    DEBUG="false" \
    HOST="0.0.0.0" \
    PORT="5000" \
    CORS_ORIGINS="" \
    LOG_LEVEL="INFO"

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 5000

# SECRET_KEY doit être fourni à l'exécution (ex. docker run -e SECRET_KEY=...).
# Lancement mono-processus avec le serveur gevent de Flask-SocketIO.
CMD ["python", "app.py"]
