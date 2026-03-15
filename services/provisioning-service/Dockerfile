FROM python:3.9-slim
WORKDIR /app
COPY services/provisioning-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/provisioning-service/ .
CMD ["python", "provisioning_service.py"]
