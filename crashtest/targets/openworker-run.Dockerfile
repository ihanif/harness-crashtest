# Linux image for the OpenWorker desktop-engine targets (openworker run), from source at a pinned commit.
# From the harnesskit root:
#   docker build -t crashtest-openworker-run:83dc779 -f crashtest/targets/openworker-run.Dockerfile crashtest/targets
#   docker run --rm -v "$PWD":/hk:ro -v "$PWD/crashtest/results":/out crashtest-openworker-run:83dc779 \
#     python3 crashtest/run.py --target openworker-run-bypass --out /out
FROM python:3.12-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /bin/uv
RUN apt-get update -q && apt-get install -y -q --no-install-recommends git curl && rm -rf /var/lib/apt/lists/*
RUN useradd -m ow
USER ow
ENV UV_TOOL_DIR=/home/ow/.uvtools UV_TOOL_BIN_DIR=/home/ow/.local/bin PATH=/home/ow/.local/bin:$PATH
RUN uv tool install "openworker @ git+https://github.com/andrewyng/openworker@83dc779b6e6f36316b4886a7ba460b687d5ae183"
WORKDIR /hk
