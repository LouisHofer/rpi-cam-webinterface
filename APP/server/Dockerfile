# Flask backend image
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies (minimal for opencv/numpy)
RUN apt-get update && apt-get install -y \
    libsm6 \
    libxext6 \
    libxrender-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE 5000

# Health check
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:5000/api/health', timeout=2)" || exit 1

# Start Flask app
CMD ["python", "backend.py"]
