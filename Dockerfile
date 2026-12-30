FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core/ core/
COPY backend/ backend/
ENV MULTISTORE_DB=/app/data/multistore.db PORT=8000
EXPOSE 8000
CMD ["python", "-m", "backend.server"]
