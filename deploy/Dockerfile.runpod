# Morpheus Studio · RunPod Serverless worker (full-precision BF16, no quantization)
#
#   docker build -f Dockerfile.runpod -t <registry>/morpheus-runpod:latest .
#   docker push <registry>/morpheus-runpod:latest
#
# Then create a RunPod Serverless endpoint on this image (A100 80 GB / H100 for
# the 7B+ engines) and paste its URL + an API key in the Production panel.
FROM runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04

ENV PYTHONUNBUFFERED=1 \
    HF_HOME=/runpod-volume/hf \
    RUNPOD_ENGINE=yue

# Serverless SDK + audio stack (soundfile bundles libsndfile: WAV/FLAC/OGG).
RUN pip install --no-cache-dir runpod "soundfile>=0.12" "numpy<2.3" "scipy>=1.13"

# YuE2 inference stack (BF16; the engine is chosen per-request via payload.engine).
# Pinned to the same commit as install_engines.bat. ACE-Step needs its repo
# (github.com/ace-step/ACE-Step-1.5) cloned at $ACESTEP_HOME on a network volume;
# MiniMax Music 3 weights land on the volume too (MINIMAX_MODEL env).
RUN pip install --no-cache-dir "transformers>=4.57,<6" "accelerate>=1.0" "diffusers>=0.40" \
    && pip install --no-cache-dir "yue2 @ git+https://github.com/multimodal-art-projection/YuE@1116bea76032bee5668e5f097294d082fa0b84f0"

COPY runpod_handler.py /app/runpod_handler.py
WORKDIR /app
CMD ["python", "-u", "runpod_handler.py"]
