#!/usr/bin/env bash
# Reproducible setup for DRFold2 MCP.

set -euo pipefail
cd "$(dirname "$0")"

DRFOLD2_REPO_URL="${DRFOLD2_REPO_URL:-https://github.com/leeyang/DRfold2.git}"
DRFOLD2_COMMIT="${DRFOLD2_COMMIT:-3667d6ac44c5b14cff94c36e0371224acb2cdae5}"
ARENA_REPO_URL="${ARENA_REPO_URL:-https://github.com/pylelab/Arena.git}"
ARENA_COMMIT="${ARENA_COMMIT:-5d57cded5aa6c30410019b28ff8d6a7551fecd79}"
MODEL_URL="${DRFOLD2_MODEL_URL:-https://zhanggroup.org/DRfold2/res/model_hub.tar.gz}"
MODEL_MD5="6129d55397f1c5dd8604f90db59297d9"
REPO_DIR="repo/DRfold2"

echo "Setting up DRFold2 MCP..."

if [ ! -x ./env/bin/python ]; then
    (command -v mamba >/dev/null 2>&1 && mamba create -p ./env python=3.11 pip -y) || \
    (command -v conda >/dev/null 2>&1 && conda create -p ./env python=3.11 pip -y) || \
    python3 -m venv ./env
fi

./env/bin/python -m pip install --requirement requirements.txt

mkdir -p repo
if [ ! -d "$REPO_DIR/.git" ]; then
    git clone "$DRFOLD2_REPO_URL" "$REPO_DIR"
fi
git -C "$REPO_DIR" fetch origin
git -C "$REPO_DIR" checkout --detach "$DRFOLD2_COMMIT"

if [ ! -d "$REPO_DIR/model_hub/RCLM" ]; then
    MODEL_ARCHIVE="$REPO_DIR/model_hub.tar.gz"
    MODEL_ARCHIVE_TMP="$MODEL_ARCHIVE.tmp"
    curl --fail --location --retry 3 --output "$MODEL_ARCHIVE_TMP" "$MODEL_URL"
    echo "$MODEL_MD5  $MODEL_ARCHIVE_TMP" | md5sum -c -
    mv "$MODEL_ARCHIVE_TMP" "$MODEL_ARCHIVE"
    tar -xzvf "$MODEL_ARCHIVE" -C "$REPO_DIR"
fi
test -d "$REPO_DIR/model_hub/RCLM" || {
    echo "Error: DRfold2 model weights were not installed" >&2
    exit 1
}

if [ ! -d "$REPO_DIR/Arena/.git" ]; then
    git clone "$ARENA_REPO_URL" "$REPO_DIR/Arena"
fi
git -C "$REPO_DIR/Arena" fetch origin
git -C "$REPO_DIR/Arena" checkout --detach "$ARENA_COMMIT"
make -C "$REPO_DIR/Arena" Arena

if command -v mamba >/dev/null 2>&1; then
    mamba install -p ./env -c conda-forge openmm -y
elif command -v conda >/dev/null 2>&1; then
    conda install -p ./env -c conda-forge openmm -y
else
    ./env/bin/python -m pip install --requirement requirements-openmm.txt
fi

echo "Setup complete for DRFold2 MCP!"
echo "To activate: conda activate ./env"
