# Runtime image contains only Python application modules and static assets; run as unprivileged UID 10001.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data PORT=8080
WORKDIR /app
# Ensure IANA business timezone data is present even in a minimal runtime image.
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
RUN groupadd -g 10001 neon-runtime && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin neon-runtime && mkdir /data && chown neon-runtime:neon-runtime /data
ARG PRODUCT_PACKAGE
COPY core/neon_core /app/core/neon_core
COPY core/static /app/core/static
COPY ${PRODUCT_PACKAGE} /app/${PRODUCT_PACKAGE}
ENV PYTHONPATH=/app/core:/app NEON_PRODUCT_STATIC=/app/static
COPY static /app/static
USER 10001:10001
EXPOSE 8080
CMD ["python","-m","neon_core.web"]
