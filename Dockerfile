FROM python:3.12-slim

WORKDIR /app

# Install dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all application modules
COPY main.py config.py memory.py vision.py voice.py prompts.py ./
COPY static/ static/

# Railway sets PORT via env var; default to 8080
ENV PORT=8080
EXPOSE 8080

# Use shell form so $PORT is expanded at runtime
CMD uvicorn main:app --host 0.0.0.0 --port $PORT
