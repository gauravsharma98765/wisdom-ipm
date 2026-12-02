# WISDOM Intelligent Portfolio Manager: web app (public mode)
# No WISDOM data is baked in: on first start the app downloads public prices (Yahoo Finance)
# and financials (Screener.in). Proprietary trade data and broker reports are never in the image.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 WISDOM_DATA=/app/data
WORKDIR /app
COPY requirements-app.txt .
RUN pip install -r requirements-app.txt
COPY src ./src
COPY app ./app
COPY docs/figures ./docs/figures
COPY .streamlit ./.streamlit
RUN mkdir -p /app/data && useradd -m appuser && chown -R appuser /app
USER appuser
EXPOSE 8501
CMD ["sh", "-c", "streamlit run app/app.py --server.port=${PORT:-8501} --server.address=0.0.0.0 --server.headless=true --browser.gatherUsageStats=false"]
