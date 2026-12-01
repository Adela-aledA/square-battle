
FROM python:3.12-slim

# Bez tohohle labelu GHCR neví, ke kterému repozitáři image patří, a balíček
# vznikne private. S ním dědí viditelnost repozitáře, tedy public, a cluster
# ho natáhne bez imagePullSecrets.
LABEL org.opencontainers.image.source="https://github.com/Adela-aledA/square-battle"

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 app \
    && chown -R app:app /app

COPY --chown=app:app . .

USER app

EXPOSE 5001

CMD ["python", "app.py"]
