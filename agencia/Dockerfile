FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY frontend ./frontend
COPY executar.py .
ENV DATA_DIR=/dados BIND_HOST=0.0.0.0 PYTHONUNBUFFERED=1
VOLUME /dados
CMD ["python", "executar.py"]
