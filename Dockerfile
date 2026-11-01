FROM condaforge/miniforge3:latest

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH=/app/src

WORKDIR /app

COPY src ./src
COPY scripts ./scripts
COPY examples ./examples
COPY configs ./configs
COPY requirements*.txt ./

ENTRYPOINT ["/opt/drfold2-env/bin/python", "/app/src/server.py"]
