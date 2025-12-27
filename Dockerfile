# Use lightweight Python image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY main.py .
COPY gen.py .
COPY README.md .

# Create the 'readme' command alias
RUN echo '#!/bin/sh\ncat /app/README.md' > /usr/local/bin/readme && chmod +x /usr/local/bin/readme

# Set entrypoint
CMD ["python", "-u", "main.py"]
