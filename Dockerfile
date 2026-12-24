FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py core.py ./
COPY .streamlit/config.toml .streamlit/config.toml
RUN useradd -u 10001 -m appuser && mkdir -p /app/data && chown -R appuser:appuser /app
USER appuser
ENV DATABASE_PATH=/app/data/attendance.db
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
