# Stage: Static assets building
FROM debian:13-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS builder-static

RUN apt-get update && apt-get install -y ca-certificates unzip wget

# Prepare user
RUN useradd --create-home one
ENV PATH="/home/one/.local/bin:$PATH"
USER one

COPY util/static-dl /usr/local/bin/static-dl
USER root
RUN static-dl \
    --url https://github.com/oven-sh/bun/releases/download/bun-v1.4.5/bun-linux-x64.zip \
    --hash 94559b3b528995a49452f9f2404cec74f2efd7d06e0a000a8cd214b02c3666eb \
    --out /tmp/bun.zip \
    && unzip /tmp/bun.zip -d /tmp \
    && install -m 755 /tmp/bun-linux-x64/bun /opt/bun \
    && chmod 755 /opt/bun
USER one

RUN mkdir /home/one/app
WORKDIR /home/one/app

COPY package.json bun.lockb ./
RUN /opt/bun install
COPY --chown=one:one assets ./assets
COPY --chown=one:one util ./util
RUN /opt/bun run build:static

# Stage: Python app building
FROM debian:13-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS builder

RUN apt-get update && apt-get install -y wget ca-certificates

# Prepare user
RUN useradd --create-home one
ENV PATH="/home/one/.local/bin:$PATH"
USER one

COPY util/static-dl /usr/local/bin/static-dl
USER root
RUN static-dl \
    --url https://github.com/astral-sh/uv/releases/download/0.13.12/uv-x86_64-unknown-linux-musl.tar.gz \
    --hash 0161ae6528adaf5e9d4520bdbe8d55f88de35a3ee6e1ec2db6da9b0358e859f1 \
    --out /tmp/uv.tar.gz \
    && mkdir /opt/uv && tar -xf /tmp/uv.tar.gz --strip-components=1 -C /opt/uv
USER one

RUN mkdir /home/one/app
WORKDIR /home/one/app

ENV UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/home/one/.cache/uv,uid=1000,gid=1000 \
    /opt/uv/uv sync --locked --compile-bytecode --no-dev --no-install-project

# Stage: Final
FROM debian:13-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0

RUN apt-get update && apt-get install -y ca-certificates dumb-init && apt-get clean

# Prepare user
RUN useradd --create-home one
ENV PATH="/home/one/.local/bin:$PATH"
USER one

# Copy runtime files from builder
COPY --from=builder /home/one/.local /home/one/.local
COPY --from=builder /home/one/app/.venv /home/one/app/.venv

# Copy source code (separate layer for faster updates)
COPY src /home/one/app/src
ENV PYTHONPATH="/home/one/app/src"

# Compile translations and bytecode for faster startup
USER root
RUN /home/one/app/.venv/bin/pybabel compile -d /home/one/app/src/orchamp_web/locales
RUN /home/one/app/.venv/bin/python -m compileall -q /home/one/app/src
USER one

# Set up static assets
COPY --from=builder-static \
    /home/one/app/src/orchamp_web/static \
    /home/one/app/src/orchamp_web/static
USER root
RUN chmod --recursive a+rX /home/one/app/src/orchamp_web/static
RUN mkdir --parents /home/one/app/config
USER one

ENV ORCHAMP_CONFIG="/home/one/app/config"

CMD ["dumb-init", "/home/one/app/.venv/bin/gunicorn", "--bind", "[::]:8080", "--worker-class", "uvicorn.workers.UvicornWorker", "orchamp_web.app:create()"]
