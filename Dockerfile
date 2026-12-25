# syntax=docker/dockerfile:1
# Image chạy Stoa Keep. Build hai giai đoạn: giai đoạn đầu cài thư viện bằng uv,
# giai đoạn sau chỉ chép môi trường đã cài sang image gọn, không có uv hay công cụ build.

ARG PYTHON_VERSION=3.13

FROM python:${PYTHON_VERSION}-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0
WORKDIR /app

# Cài thư viện trước, tách khỏi code: đổi code không phải tải lại thư viện.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable


FROM python:${PYTHON_VERSION}-slim AS runtime
RUN groupadd --system stoa && useradd --system --gid stoa --home-dir /app stoa
WORKDIR /app

COPY --from=builder --chown=stoa:stoa /app/.venv /app/.venv
COPY --chown=stoa:stoa alembic.ini ./
COPY --chown=stoa:stoa migrations ./migrations
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/entrypoint.sh

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STOA_HOST=0.0.0.0 \
    STOA_PORT=8000

# Commit của bản build, để deploy hỏi /health xem server đã chạy bản này chưa. Đặt cuối để đổi commit không
# làm mất cache của các lớp trên.
ARG REVISION=local
ENV STOA_REVISION=${REVISION}

# Chạy bằng user thường, không phải root
USER stoa
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['STOA_PORT'] + '/health', timeout=3)"]

ENTRYPOINT ["entrypoint.sh"]
CMD ["stoa-keep"]
