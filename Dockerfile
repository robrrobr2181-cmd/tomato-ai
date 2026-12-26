FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements-lite.txt .
RUN pip install -r requirements-lite.txt
COPY backend/ .
CMD ["sh","-c","GATEWAY_URL=http://127.0.0.1:${PORT:-8000} python worker.py & exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
