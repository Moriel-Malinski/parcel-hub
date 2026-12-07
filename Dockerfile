FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server ./server
COPY web ./web
COPY run.py parcelhub_mcp.py ./
COPY custom_carriers ./custom_carriers
ENV PARCELHUB_DATA=/app/data PYTHONUNBUFFERED=1 PARCELHUB_SELF_UPDATE=0
VOLUME /app/data
EXPOSE 8787
CMD ["python", "run.py", "--host", "0.0.0.0", "--port", "8787"]
