FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PARCELHUB_DATA=/app/data PYTHONUNBUFFERED=1
EXPOSE 8787
# The entrypoint re-checks requirements on every start, so a one-click update
# that added a library keeps working after the container is recreated.
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
