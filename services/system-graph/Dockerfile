FROM python:3.9-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV NEO4J_URI=bolt://neo4j:7687
ENV NEO4J_USER=neo4j
ENV NEO4J_PASSWORD=password
ENV NATS_URL=nats://nats:4222

COPY services/system-graph/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/system-graph/ .

CMD ["python", "graph_mapper.py"]
