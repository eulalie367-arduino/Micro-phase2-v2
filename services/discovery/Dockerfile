FROM python:3.9-slim

WORKDIR /app

# Set Python environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Set Application environment variables
ENV NATS_URL=nats://nats:4222
ENV SIMULATED=true

RUN apt-get update && apt-get install -y \
    usbutils \
    libusb-1.0-0-dev \
    && rm -rf /var/lib/apt/lists/*

COPY services/discovery/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the actual discovery source
COPY services/discovery/ .

CMD ["python", "discovery.py"]
