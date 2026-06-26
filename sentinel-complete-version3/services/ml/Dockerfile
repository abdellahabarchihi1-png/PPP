FROM python:3.11-slim

WORKDIR /app

# Dépendances système pour scikit-learn / shap
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc g++ && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Dossier des modèles (monté en volume dans docker-compose)
RUN mkdir -p /app/models

EXPOSE 8004

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8004"]
