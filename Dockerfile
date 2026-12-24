# The Fallen Aeons website. Only the program goes in here: the writing is in Postgres,
# and pictures and game files are in folders mounted from the server.
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

COPY app.py database.py signin.py move_to_postgres.py map_locations.json ./
COPY static static
COPY templates templates

ENV FR_DATA=/data FR_GAME_FILES=/game FR_HOST=0.0.0.0 FR_HTTPS=1 FR_BEHIND_PROXY=1 PORT=8765
# A plain user with no rights. /data and /game on the server must belong to this number.
USER 10001:10001
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/home', timeout=4)"]
CMD ["python", "app.py"]
