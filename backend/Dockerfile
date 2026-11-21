FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    MEDRAG_DATA_DIR=/var/lib/medrag HOME=/home/app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    useradd --uid 10001 --create-home app && \
    mkdir -p /var/lib/medrag /home/app/.cache/chroma && \
    chown -R app:app /var/lib/medrag /home/app
COPY --chown=app:app . .
RUN chmod +x ./entrypoint.sh
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=4)"
ENTRYPOINT ["./entrypoint.sh"]
