FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY web web
COPY extension extension
COPY start.sh .
RUN useradd -m candipilot && chown -R candipilot /srv
USER candipilot
EXPOSE 8000
CMD ["./start.sh"]
