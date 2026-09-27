#!/bin/bash
# Quick setup script for DRFold2 MCP
# Ab initio RNA 3D structure prediction

set -e
cd "$(dirname "$0")"

echo "Setting up DRFold2 MCP..."

# Create conda/mamba environment with Python 3.11
(command -v mamba >/dev/null 2>&1 && mamba create -p ./env python=3.11 pip -y) || \
(command -v conda >/dev/null 2>&1 && conda create -p ./env python=3.11 pip -y) || \
(echo "Warning: Neither mamba nor conda found, creating venv instead" && python3 -m venv ./env)

# Install Python dependencies
./env/bin/pip install torch numpy scipy biopython loguru click pandas tqdm

# Install MCP dependencies
./env/bin/pip install --force-reinstall --no-cache-dir fastmcp

# Build DRfold2 if repo exists
if [ -d repo/DRfold2 ]; then
    cd repo/DRfold2
    bash install.sh
    if [ -d Arena ]; then
        cd Arena && make Arena && cd ..
    fi
    cd ../..
fi

# Install OpenMM
(command -v mamba >/dev/null 2>&1 && mamba install -p ./env -c conda-forge openmm -y) || \
(command -v conda >/dev/null 2>&1 && conda install -p ./env -c conda-forge openmm -y) || \
echo "Warning: Neither mamba nor conda found, skipping openmm installation"

echo "Setup complete for DRFold2 MCP!"
echo "To activate: conda activate ./env"
