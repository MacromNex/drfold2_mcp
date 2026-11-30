FROM condaforge/miniforge3:24.11.3-2

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /app

# Single env at /app/env: the server imports the scripts in-process, and the job
# manager launches scripts via `mamba run -p ./env` (cwd=/app).
# OpenMM (structure refinement) comes from conda-forge.
RUN mamba create -y -p /app/env -c conda-forge python=3.11 pip openmm=8.4.0 && mamba clean -afy
# The scripts hard-code device "cpu" (DEFAULT_CONFIG) and the server never passes a
# device, so the CPU torch build is used; no GPU is needed.
RUN /app/env/bin/pip install --no-cache-dir \
      torch==2.4.1 --index-url https://download.pytorch.org/whl/cpu
RUN /app/env/bin/pip install --no-cache-dir \
      fastmcp==2.14.1 "mcp<2" pydantic-settings loguru numpy==2.2.6 scipy==1.16.3 \
      pandas==2.3.3 biopython==1.86 click tqdm

# DRfold2 source (scripts use MCP_ROOT/repo/DRfold2), pinned commit
ARG DRFOLD2_COMMIT=01b5b1f05fc48fee5980b4ecb97f8063d7b8c2c4
ARG ARENA_COMMIT=5d57cded5aa6c30410019b28ff8d6a7551fecd79
RUN for i in 1 2 3; do git clone https://github.com/leeyang/DRfold2 /app/repo/DRfold2 && break || (rm -rf /app/repo/DRfold2; sleep 5); done \
    && git -C /app/repo/DRfold2 checkout ${DRFOLD2_COMMIT} \
    && rm -rf /app/repo/DRfold2/.git \
    && for i in 1 2 3; do git clone https://github.com/pylelab/Arena.git /app/repo/DRfold2/Arena && break || (rm -rf /app/repo/DRfold2/Arena; sleep 5); done \
    && git -C /app/repo/DRfold2/Arena checkout ${ARENA_COMMIT} \
    && rm -rf /app/repo/DRfold2/Arena/.git \
    && apt-get update && apt-get install -y --no-install-recommends g++ make \
    && make -C /app/repo/DRfold2/Arena Arena CC=g++ \
    && apt-get purge -y g++ make && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* \
    && /app/repo/DRfold2/Arena/Arena 2>&1 | head -3 || true

# Bake DRfold2 weights (model_hub/RCLM + model_hub/cfg_9*/model_*), ~1.3 GB tarball.
# The server throttles single connections (~120 KB/s), so download with 16 parallel ranges.
RUN apt-get update && apt-get install -y --no-install-recommends aria2 \
    && cd /app/repo/DRfold2 \
    && aria2c -q -x16 -s16 -k1M --max-tries=5 -o model_hub.tar.gz https://zhanggroup.org/DRfold2/res/model_hub.tar.gz \
    && tar -xzf model_hub.tar.gz && rm model_hub.tar.gz \
    && apt-get purge -y aria2 && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* \
    && ls model_hub/RCLM/epoch_67000 model_hub/cfg_95 \
    && chmod -R a+rX model_hub

COPY --chmod=a+rX src/ ./src/
COPY --chmod=a+rX scripts/ ./scripts/
COPY --chmod=a+rX configs/ ./configs/
COPY --chmod=a+rX examples/ ./examples/

# Scripts default to cwd-relative outputs (basic_prediction.pdb, ensemble_prediction/,
# model_inference/), so /app itself (not recursively) is writable too.
RUN mkdir -p /app/jobs /app/results /app/tmp \
    && chmod a+rwx /app /app/jobs /app/results /app/tmp

ENV HOME=/tmp \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    NUMBA_CACHE_DIR=/tmp/numba_cache \
    TORCHINDUCTOR_CACHE_DIR=/tmp/torch_cache \
    PATH=/app/env/bin:$PATH
ENTRYPOINT []
CMD ["/app/env/bin/python", "src/server.py"]
