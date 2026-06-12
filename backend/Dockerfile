FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create uploads directory and non-root user
RUN mkdir -p uploads \
    && groupadd -g 1001 appuser && useradd -u 1001 -g appuser -m appuser \
    && chown -R appuser:appuser /app

# Ensure uploads mount point is writable by appuser
# Docker volumes are mounted as root:root by default; this entrypoint fixes ownership
COPY <<'EOF' /app/entrypoint.sh
#!/bin/bash
mkdir -p /app/uploads
chown appuser:appuser /app/uploads 2>/dev/null || true
exec gosu appuser "$@"
EOF
RUN chmod +x /app/entrypoint.sh && apt-get update && apt-get install -y gosu && rm -rf /var/lib/apt/lists/*

USER appuser

# Expose port
EXPOSE 8000

# Run the application via entrypoint (fixes volume ownership, then drops to appuser)
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
