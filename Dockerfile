# The "box" that holds the whole app: kitchen (FastAPI) + dining room (Streamlit)
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 HF_HOME=/app/.hf

# 1. Tools. The small CPU-only version of torch keeps the box much smaller
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt

# 2. Our code, the ready-made summary files and the annual reports
COPY . .

# 3. Build the searchable library once, inside the box (no Gemini needed for this)
RUN python -m app.build_store

# 4. Start both: the API inside, the screen outside
EXPOSE 8000 8501
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000 & streamlit run app/screen.py --server.port 8501 --server.address 0.0.0.0 --server.headless true"]
