FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python manage.py collectstatic --noinput
RUN useradd --create-home compiler && mkdir -p /data && chown -R compiler:compiler /app /data
USER compiler
ENV COMPILER_DATA_DIR=/data
CMD ["python", "serve.py"]
