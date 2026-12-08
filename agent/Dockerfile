FROM python:3.12-slim

WORKDIR /app

# Install Python dependencies
COPY agent/requirements.txt /app/agent/requirements.txt
RUN pip install --no-cache-dir -r /app/agent/requirements.txt

# Copy agent, schema, dev data, and built frontend
COPY agent /app/agent
COPY schema /app/schema
COPY dev /app/dev
COPY eval /app/eval
COPY frontend/dist /app/frontend/dist

WORKDIR /app/agent
EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
