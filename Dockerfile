FROM apache/airflow:2.9.3-python3.11

# WeasyPrint requires Pango + Cairo for HTML rendering
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libcairo2 \
        libgdk-pixbuf-2.0-0 \
        fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

USER airflow
RUN pip install --no-cache-dir \
        requests>=2.31.0 \
        pydantic>=2.0 \
        weasyprint>=61.0
