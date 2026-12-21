# LOCAL: arm64 twin of the course worker (code/docker/Dockerfile, module 1) and of the
# cookbook's Sana server (templates/endpoint-sana). Same torch, same pins, same /app layout;
# only the base differs, because pytorch/pytorch:2.13.0-cuda13.0 is published for amd64 only.
#   docker build -t santa-worker:local -f localcloud/docker/Dockerfile \
#     --build-context course=../production-ai-agents-for-media-generation/01-consistent-media-generation-on-serverless-gpus localcloud/docker
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/cache/huggingface HF_HUB_DISABLE_TELEMETRY=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng git && rm -rf /var/lib/apt/lists/*
RUN pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cu130
COPY --from=course code/docker/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt fastapi==0.141.1 uvicorn==0.52.1

RUN mkdir -p /cache /data
COPY --from=course code/common.py code/models.py code/batch_inference.py /app/
COPY --from=course assets/kids.csv assets/4_jingle.mp3 /assets/
COPY --from=course assets/fonts /assets/fonts
COPY serve.py /app/serve.py

# LOCAL: see the file; unified memory needs the GPU opened before the weights are read
COPY sitecustomize.py /usr/local/lib/python3.12/site-packages/sitecustomize.py
# LOCAL: Triton compiles its launcher with a C compiler, which the slim base image lacks
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev && rm -rf /var/lib/apt/lists/*
