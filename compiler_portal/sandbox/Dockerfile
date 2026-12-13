FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ libc6-dev \
    && rm -rf /var/lib/apt/lists/*
# Render SDK starts the supervisor, which drops privileges for student processes.
USER root
WORKDIR /tmp
ENV LANG=C.UTF-8
CMD ["sleep", "infinity"]
