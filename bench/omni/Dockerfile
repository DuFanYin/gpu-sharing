# vLLM-Omni dev image: the same vLLM 0.33.0 base as the official docker/Dockerfile.cuda, with the Omni dependencies, and the source installed editable at /opt/vllm-omni.
# At run time, mount a local clone at /opt/vllm-omni to use code from any branch (no rebuild). Skips two steps of the official image: the LMCache rebuild and the telemetry patch.
# Build (context is a vllm-omni clone): docker build -f <this file> -t omni-dev:v0.33.0 <src>/vllm-omni
# Other base: --build-arg BASE=vllm/vllm-openai:nightly -t omni-dev:nightly (the elastic-memory experiments need the extensible KV of vLLM ≥0.34)
ARG BASE=vllm/vllm-openai:v0.33.0@sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e
FROM ${BASE}
ENV UV_OVERRIDE=""
COPY requirements /tmp/omni-req
RUN uv pip install --system --no-cache -r /tmp/omni-req/cuda.txt
# minimal dependencies for unit tests (the dev extra is too heavy, so only pytest plugins)
RUN uv pip install --system --no-cache pytest==9.1.1 pytest-asyncio==1.4.0 pytest-mock==3.15.1 pytest-subtests==0.15.0 websockets==16.1 "filelock>=3.16.1,<4"
COPY . /opt/vllm-omni
RUN SETUPTOOLS_SCM_PRETEND_VERSION=0.33.0.dev0 uv pip install --system --no-cache --no-deps -e /opt/vllm-omni
# switch to cuDNN 9.25.1 as the official image does (9.24 under Torch 2.14 breaks the Qwen-Image 2.1 pixel gate)
RUN uv pip install --target /opt/vllm-omni-cudnn --no-deps --only-binary=:all: --require-hashes -r /tmp/omni-req/cudnn-runtime.txt
ENV LD_PRELOAD="/opt/vllm-omni-cudnn/nvidia/cudnn/lib/libcudnn.so.9"
ENV LD_LIBRARY_PATH="/opt/vllm-omni-cudnn/nvidia/cudnn/lib:/usr/local/nvidia/lib:/usr/local/nvidia/lib64"
ENTRYPOINT []
