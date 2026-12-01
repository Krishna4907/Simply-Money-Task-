FROM python:3.12-slim
WORKDIR /app
COPY app/ ./app/
COPY tests/ ./tests/
COPY verify.sh Makefile README.md ./
RUN mkdir -p data && useradd -m appuser && chown -R appuser:appuser /app
USER appuser
ENV PORT=8000 KUBER_DB=/app/data/kuber.db PRICE_URL=
EXPOSE 8000
CMD ["python", "-m", "app.main"]
