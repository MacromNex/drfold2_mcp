#!/usr/bin/env bash
# Reproducible setup for DRFold2 MCP.

set -euo pipefail
cd "$(dirname "$0")"

DRFOLD2_REPO_URL="${DRFOLD2_REPO_URL:-https://github.com/leeyang/DRfold2.git}"
DRFOLD2_COMMIT="${DRFOLD2_COMMIT:-3667d6ac44c5b14cff94c36e0371224acb2cdae5}"
ARENA_REPO_URL="${ARENA_REPO_URL:-https://github.com/pylelab/Arena.git}"
ARENA_COMMIT="${ARENA_COMMIT:-5d57cded5aa6c30410019b28ff8d6a7551fecd79}"
MODEL_URL="${DRFOLD2_MODEL_URL:-}"
MODEL_ARCHIVE_INPUT="${DRFOLD2_MODEL_ARCHIVE:-}"
MODEL_MD5="${DRFOLD2_MODEL_MD5:-}"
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

MODEL_TREE_VALID=0
if ./env/bin/python scripts/lib/model_validation.py \
    --repo "$REPO_DIR" --quiet >/dev/null 2>&1; then
    MODEL_TREE_VALID=1
fi

if [ "$MODEL_TREE_VALID" -ne 1 ]; then
    MODEL_ARCHIVE="$REPO_DIR/model_hub.tar.gz"
    MODEL_ARCHIVE_TMP="$MODEL_ARCHIVE.tmp"
    if [ -z "$MODEL_MD5" ]; then
        echo "Error: set DRFOLD2_MODEL_MD5 to a trusted checksum for the model archive." >&2
        exit 1
    fi
    if [ -n "$MODEL_ARCHIVE_INPUT" ]; then
        cp "$MODEL_ARCHIVE_INPUT" "$MODEL_ARCHIVE_TMP"
    elif [ -n "$MODEL_URL" ]; then
        curl --fail --location --retry 3 --output "$MODEL_ARCHIVE_TMP" "$MODEL_URL"
    else
        echo "Error: set DRFOLD2_MODEL_ARCHIVE or both DRFOLD2_MODEL_URL and DRFOLD2_MODEL_MD5." >&2
        exit 1
    fi
    echo "$MODEL_MD5  $MODEL_ARCHIVE_TMP" | md5sum -c -
    mv "$MODEL_ARCHIVE_TMP" "$MODEL_ARCHIVE"
    case "$MODEL_ARCHIVE" in
        *.zip) ./env/bin/python -m zipfile -e "$MODEL_ARCHIVE" "$REPO_DIR" ;;
        *) tar -xzvf "$MODEL_ARCHIVE" -C "$REPO_DIR" ;;
    esac
fi
if ! ./env/bin/python scripts/lib/model_validation.py --repo "$REPO_DIR"; then
    echo "Error: DRfold2 model weights are incomplete or invalid" >&2
    exit 1
fi

if [ ! -d "$REPO_DIR/Arena/.git" ]; then
    git clone "$ARENA_REPO_URL" "$REPO_DIR/Arena"
fi
git -C "$REPO_DIR/Arena" fetch origin
git -C "$REPO_DIR/Arena" checkout --detach "$ARENA_COMMIT"

# The pinned Arena Makefile defaults to clang++. Fall back to g++ when clang++
# is unavailable and the caller has not already selected a compiler.
if ! command -v clang++ >/dev/null 2>&1 && command -v g++ >/dev/null 2>&1; then
    case " ${MAKEFLAGS:-} " in
        *" CC="*) ;;
        *) export MAKEFLAGS="${MAKEFLAGS:+${MAKEFLAGS} }CC=g++" ;;
    esac
fi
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
