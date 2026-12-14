FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
RUN chmod -R a+rX /srv/app
EXPOSE 8765
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8765","--no-access-log","--log-level","warning"]
