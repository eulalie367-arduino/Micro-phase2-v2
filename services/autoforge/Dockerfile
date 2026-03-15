FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY services/autoforge/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy service code
COPY services/autoforge/ /app/services/autoforge/
COPY services/__init__.py /app/services/__init__.py 2>/dev/null || true

# Set Python path so the package is importable as services.autoforge
ENV PYTHONPATH=/app

# Default: run the orchestrator
CMD ["python", "-m", "services.autoforge.orchestrator"]
