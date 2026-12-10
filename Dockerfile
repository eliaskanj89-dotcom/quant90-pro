FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
COPY dashboard ./dashboard
RUN pip install --no-cache-dir -e ".[dashboard,mcp]"
ENV QUANT90_DATA_DIR=/app/data QUANT90_DB_URL=sqlite:////app/data/quant90.sqlite
VOLUME ["/app/data"]
EXPOSE 8501
CMD ["streamlit", "run", "dashboard/app.py", "--server.address=0.0.0.0"]
