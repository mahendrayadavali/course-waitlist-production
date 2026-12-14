# Pinned by digest so every build starts from the same scanned base. Dependabot (docker ecosystem)
# opens a PR when python:3.12-slim publishes a new digest.
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    FORWARDED_ALLOW_IPS=127.0.0.1

RUN groupadd --system app && useradd --system --gid app --home-dir /app app
WORKDIR /app

# Apply Debian security updates published after the base image was built, so the Trivy gate passes
# without waiting for a new python:3.12-slim tag.
# The RDS CA bundle is verified against a pinned SHA-256. Update the checksum when AWS rotates the bundle.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && curl -fsSL https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem \
       -o /etc/ssl/certs/aws-rds-global-bundle.pem \
    && echo "90a6f1a7978a1b1b096dca6c57511ca48d3b8cf052f8e704baf358f34ea2f21b  /etc/ssl/certs/aws-rds-global-bundle.pem" | sha256sum -c - \
    && apt-get purge -y --auto-remove curl \
    && rm -rf /var/lib/apt/lists/*

# Hash-verified install: every wheel must match the hashes in requirements.lock.
COPY requirements.lock .
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
# pip and setuptools are not needed at runtime; removing them also removes the bundled copies the image scan flags.
RUN pip uninstall -y pip setuptools wheel

COPY app ./app
COPY alembic.ini .
COPY migrations ./migrations
COPY scripts ./scripts

USER app
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health/live', timeout=2)"
# Only the VPC range (set per environment) may supply X-Forwarded-* headers.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\""]
