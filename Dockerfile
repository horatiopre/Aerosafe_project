# Image unique du projet : collecte (Lot 1), règles (Lot 3) et API (Lot 2).
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app:/app/api
# Les dépendances d'abord : cette couche reste en cache tant que les listes ne changent pas.
COPY requirements.txt ./requirements.txt
COPY api/requirements.txt ./api/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt -r api/requirements.txt
COPY . .
ENTRYPOINT ["python", "-m"]
CMD ["aerosafe", "--help"]
