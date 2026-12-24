# One image for every BLIN program (validator, miner, localnet setup), on any 64-bit Linux, x86-64 or ARM.
# The engine is compiled for the CPU of the machine that builds the image.
FROM python:3.12-slim AS engine
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake git ninja-build ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY scripts/build_engine.sh scripts/
# apart: Docker keeps the download when only our patch changes
RUN scripts/build_engine.sh source
COPY engines/llamacpp/ engines/llamacpp/
RUN scripts/build_engine.sh

FROM python:3.12-slim
# iproute2: tc, to give a simulated device its network delay; libgomp1: the engine's CPU threads
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    HF_HOME=/hf BLIN_MODELS=/hf/blin BLIN_IN_DOCKER=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev
COPY --from=engine /src/engines/llamacpp/build/blin-shard engines/llamacpp/build/
COPY blin blin
COPY scripts scripts
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/blin-entrypoint
ENTRYPOINT ["blin-entrypoint"]
