FROM python:3.11-slim

WORKDIR /app

COPY app.py ./
COPY algorithms ./algorithms
COPY map_data ./map_data
COPY benchmarks ./benchmarks
COPY static ./static
COPY data ./data

ENV HOST=0.0.0.0
ENV PORT=8080

EXPOSE 8080

CMD ["python3", "app.py"]
