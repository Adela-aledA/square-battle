
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 app \
    && chown -R app:app /app

COPY --chown=app:app . .

USER app

EXPOSE 5001

CMD ["python", "app.py"]
