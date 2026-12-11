FROM runpod/pytorch:2.8.0-py3.11-cuda12.8.1-cudnn-devel-ubuntu22.04
ENV PYTHONUNBUFFERED=1 HF_HOME=/runpod-volume/hf RUNPOD_ENGINE=yue
RUN apt-get update && apt-get install -y --no-install-recommends git ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/*
# torch 2.10.0 cu128 — YuE2's pinned torch, same wheel index as install_engines.bat.
RUN pip install --no-cache-dir torch==2.10.0 --index-url https://download.pytorch.org/whl/cu128
# transformers 4.57.6 — the 5.x series removed GenerationMixin / changed the
# cache internals used by the models' remote code ("Could not import module
# 'PreTrainedModel'"), so the whole image stays on the 4.x line.
RUN pip install --no-cache-dir runpod soundfile scipy "transformers==4.57.6" "huggingface-hub==0.36.2" "accelerate>=1.0,<2" "diffusers>=0.40" einops omegaconf sentencepiece protobuf
RUN git clone https://github.com/multimodal-art-projection/YuE /opt/YuE && cd /opt/YuE && git checkout 1116bea76032bee5668e5f097294d082fa0b84f0 && pip install --no-cache-dir .
COPY handler.py /app/handler.py
WORKDIR /app
CMD ["python", "-u", "handler.py"]
