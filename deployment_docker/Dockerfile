FROM python:3.14-slim

WORKDIR /app

# System deps for matplotlib/duckdb wheels (kept minimal)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY app.py ./
COPY pages/ ./pages/
COPY prompts/ ./data/prompts/
COPY queries/ ./data/queries/
COPY data_dictionary/ ./data/data_dictionary/
COPY business_glossary/ ./data/business_glossary/
COPY data/ ./data/
# Create directories for data and GPX files
RUN mkdir -p data/data_files/gpx_files data/logs data/garmin_tokens

EXPOSE 8501

ENV STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHERUSAGESTATS=false \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501

CMD ["streamlit", "run", "app.py"]
