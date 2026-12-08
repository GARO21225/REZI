FROM python:3.11-slim

WORKDIR /app
# imports du projet trouvés quel que soit le lanceur (uvicorn, alembic, celery)
ENV PYTHONPATH=/app

# Dépendances système
RUN apt-get update && apt-get install -y \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

# Dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code source
COPY . .

# Dossiers uploads
RUN mkdir -p uploads/photos uploads/documents

EXPOSE 8000

CMD sh -c "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000"
