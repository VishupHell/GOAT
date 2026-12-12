FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_APP=app:create_app \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir pip==26.3.1 \
    && pip install --no-cache-dir -r requirements.txt && pip check \
    && pip uninstall -y setuptools

# Deliberate trade-off: the base image is pinned by digest, but OS packages are
# upgraded at build time to close known CVEs, so two builds may differ in OS
# package versions. Rebuild and rescan the image (Trivy) before each release.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

COPY app ./app
COPY migrations ./migrations
COPY run.sh .

RUN useradd --uid 10001 --create-home appuser && chmod 0555 run.sh
USER 10001:10001

EXPOSE 8000
ENTRYPOINT ["./run.sh"]
