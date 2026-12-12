FROM runpod/pytorch:2.8.0-py3.11-cuda12.8.1-cudnn-devel-ubuntu22.04
ENV PYTHONUNBUFFERED=1 HF_HOME=/opt/hf RUNPOD_ENGINE=yue
RUN apt-get update && apt-get install -y --no-install-recommends git ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/*
# torch 2.10.0 cu128 — YuE2's pinned torch, same wheel index as install_engines.bat.
RUN pip install --no-cache-dir torch==2.10.0 --index-url https://download.pytorch.org/whl/cu128
# transformers 4.57.6 + huggingface-hub 0.36.2 — YuE2's pins. diffusers is NOT
# installed here on purpose: it needs huggingface-hub>=1.32 while transformers
# 4.x requires <1.0 — irreconcilable in one env (the failed build). MiniMax
# lives in its own interpreter below, like the per-engine venvs of
# install_engines.bat, and handler.py runs it as a subprocess.
RUN pip install --no-cache-dir runpod soundfile scipy "transformers==4.57.6" "huggingface-hub==0.36.2" "accelerate>=1.0,<2" einops omegaconf sentencepiece protobuf
RUN git clone https://github.com/multimodal-art-projection/YuE /opt/YuE && cd /opt/YuE && git checkout 1116bea76032bee5668e5f097294d082fa0b84f0 && pip install --no-cache-dir .
# torchvision/torchaudio ship in the base image compiled for torch 2.8 and are
# broken (and unused) once torch is upgraded — remove them before pip check.
RUN pip uninstall -y torchvision torchaudio || true
# Fail the build — not the job — if the env cannot import what the remote code
# needs (catches a bad transformers resolution at image build time). No model
# download: this only exercises the import chain. set -x echoes each step so
# the build log names the exact failure.
RUN set -ex \
    && (pip check || echo "WARN pip check: base-image leftovers (pygobject/pycairo etc.) — ignoring") \
    && python -c "import transformers, torch, huggingface_hub; print('VERS transformers', transformers.__version__, '| torch', torch.__version__, '| hf-hub', huggingface_hub.__version__)" \
    && python -c "import transformers; assert transformers.__version__ == '4.57.6', transformers.__version__; print('OK assert')" \
    && python -c "from transformers import GenerationMixin, PretrainedConfig, PreTrainedModel; print('OK core')" \
    && python -c "from transformers import AutoProcessor, MusicgenForConditionalGeneration; print('OK musicgen')" \
    && python -c "from yue2 import YuE2Pipeline; print('OK yue2')"
# Pre-fetch the model weights INTO the image (~8 GB): a cold worker would
# otherwise burn the whole job budget on the HF download and hit Max Job Time.
# Download happens once, here, at build time. Add more engines the same way.
RUN python -c "from huggingface_hub import snapshot_download; snapshot_download('m-a-p/YuE2-3B'); snapshot_download('m-a-p/YuE2-Vae'); print('yue2 weights cached')"
# MiniMax Music 3 isolated env: torch 2.7.1 + diffusers + transformers (new stack).
RUN pip install --no-cache-dir uv \
    && uv venv -q --python 3.11 /opt/venvs/minimax \
    && uv pip install -q --python /opt/venvs/minimax/bin/python torch==2.7.1 --index-url https://download.pytorch.org/whl/cu128 \
    && uv pip install -q --python /opt/venvs/minimax/bin/python "diffusers>=0.40" transformers accelerate soundfile "numpy<2.3"
COPY handler.py /app/handler.py
WORKDIR /app
CMD ["python", "-u", "handler.py"]
