# Runtime image contains only Python application modules and static assets; run as unprivileged UID 10001.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data PORT=8080
WORKDIR /app
# Ensure IANA business timezone data is present even in a minimal runtime image.
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
RUN groupadd -g 10001 neon-operations && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin neon-operations && mkdir /data && chown neon-operations:neon-operations /data
COPY neon_operations /app/neon_operations
COPY static /app/static
USER 10001:10001
EXPOSE 8080
CMD ["python","-m","neon_operations.web"]
