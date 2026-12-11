FROM runpod/pytorch:2.8.0-py3.11-cuda12.8.1-cudnn-devel-ubuntu22.04
ENV PYTHONUNBUFFERED=1 HF_HOME=/runpod-volume/hf RUNPOD_ENGINE=yue
RUN apt-get update && apt-get install -y --no-install-recommends git ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir runpod soundfile numpy scipy transformers accelerate diffusers
RUN git clone https://github.com/multimodal-art-projection/YuE /opt/YuE && cd /opt/YuE && git checkout 1116bea76032bee5668e5f097294d082fa0b84f0 && pip install --no-cache-dir tiktoken einops omegaconf sentencepiece protobuf && pip install --no-cache-dir .
COPY handler.py /app/handler.py
WORKDIR /app
CMD ["python", "-u", "handler.py"]
