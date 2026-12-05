FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/studentos
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-production.txt && useradd --system --create-home studentos
COPY app app
COPY web web
COPY migrations migrations
RUN mkdir var && chown studentos:studentos var
USER studentos
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
