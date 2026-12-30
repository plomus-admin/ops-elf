# ---------------------------------------------------------------------------
# Ugly Sweater Ops Elf — optional container image
#
# You do NOT need Docker on a Fly.io Sprite: a Sprite 2 is a full Ubuntu Linux
# machine with Python 3 already installed. This Dockerfile is for running the
# same dashboard anywhere else (a local preview, CI, a Fly Machine, etc.).
#
#   docker build -t ugly-sweater-ops-elf .
#   docker run --rm -p 8080:8080 ugly-sweater-ops-elf                              # live mode (needs the Sprites gateway)
#   docker run --rm -p 8080:8080 ugly-sweater-ops-elf python3 server.py --demo    # keyless demo
# ---------------------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPS_ELF_HOST=0.0.0.0 \
    OPS_ELF_PORT=8080 \
    OPS_ELF_STATE_DIR=/data

WORKDIR /app

COPY server.py ./
COPY public ./public/
COPY run_ops_elf.sh ./
COPY cron.example ./
COPY README.md ./

RUN chmod +x /app/run_ops_elf.sh && mkdir -p /data

EXPOSE 8080
VOLUME ["/data"]

# Live mode by default: reads GitHub + OpenRouter through the Sprites connector
# gateway (http://sprite.internal/v1/gateway/...), which only exists inside a Sprite.
# For a keyless local demo:  docker run -p 8080:8080 <image> python3 server.py --demo --port 8080
CMD ["python3", "server.py", "--host", "0.0.0.0", "--port", "8080"]
