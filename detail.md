# DRfold2 MCP

> Ab initio RNA 3D structure prediction using the RNA Composite Language Model (RCLM) with end-to-end learning and geometric optimization. This MCP tool provides access to DRfold2's advanced deep learning models for RNA structure prediction, ensemble generation, and molecular dynamics refinement.

## Table of Contents
- [Quick Start](#quick-start)
- [Claude Code Integration](#claude-code-integration-recommended)
- [Manual Testing and Development](#manual-testing-and-development)
- [Troubleshooting](#troubleshooting)
- [Available Tools](#available-tools)
- [Workflow Examples](#workflow-examples)
- [Claude Desktop Integration](#claude-desktop-integration)
- [Gemini CLI Integration](#gemini-cli-integration)
- [Use Case Scripts](#use-case-scripts)
- [Demo Data](#demo-data)
- [Directory Structure](#directory-structure)
- [Features](#features)
- [Performance Benchmarks](#performance-benchmarks)

## Quick Start

### Prerequisites
- Conda or Mamba (mamba recommended for faster installation)
- Python 3.11 (tested and verified)
- CUDA (optional, for GPU acceleration)

### Quick Setup

The easiest way to set up the environment is using the provided setup script:

```bash
cd drfold2_mcp
bash quick_setup.sh
```

This creates the environment from the pinned requirements, checks out DRfold2
commit `3667d6ac44c5b14cff94c36e0371224acb2cdae5`, installs and verifies the
model archive, pins Arena, and builds the executable. The script exits nonzero
instead of reporting success if any required source, model, or build step fails.
It also revalidates an existing model tree and selects `g++` automatically when
`clang++` is unavailable. Because the official server and Kaggle mirror serve
different archives, the model checksum must be paired with the exact source:

```bash
DRFOLD2_MODEL_ARCHIVE=/path/to/drfold2-models.zip \
DRFOLD2_MODEL_MD5=6129d55397f1c5dd8604f90db59297d9 \
bash quick_setup.sh
```

### Manual Installation (Alternative)

If you prefer manual installation:

```bash
# Create conda environment
mamba create -p ./env python=3.11 pip -y
mamba activate ./env

# Install the pinned runtime
pip install -r requirements.txt

# Fetch the audited upstream source
git clone https://github.com/leeyang/DRfold2.git repo/DRfold2
git -C repo/DRfold2 checkout --detach 3667d6ac44c5b14cff94c36e0371224acb2cdae5

# Download from the official host
cd repo/DRfold2
curl --fail --location --proto '=https' \
  --output model_hub.tar.gz \
  https://zhanggroup.org/DRfold2/res/model_hub.tar.gz
sha256sum model_hub.tar.gz
tar -xzvf model_hub.tar.gz

# If the official binary transfer stalls, use the author-recommended mirror.
# The Kaggle CLI requires your own API credentials.
kaggle datasets download -d jaejohn/drfold2 -p .
echo "6129d55397f1c5dd8604f90db59297d9  drfold2.zip" | md5sum -c -
python -m zipfile -e drfold2.zip .

# Build Arena
git clone https://github.com/pylelab/Arena.git
git -C Arena checkout --detach 5d57cded5aa6c30410019b28ff8d6a7551fecd79
make -C Arena Arena
cd ../..

# Optional: Install OpenMM for structure refinement
mamba install -c conda-forge openmm -y
```

## Claude Code Integration (Recommended)

### Installation for Claude Code

1. **Complete the environment setup** (steps above)

2. **Register the MCP server with Claude Code**:
   ```bash
   # Navigate to your MCP directory (use full absolute path)
   cd /path/to/drfold2_mcp

   # Register server with Claude Code
   claude mcp add DRfold2 -- $(pwd)/env/bin/python3.11 $(pwd)/src/server.py

   # Verify registration
   claude mcp list
   # Should show: DRfold2: ... - ✓ Connected
   ```

3. **Test the integration**:
   ```bash
   # Open Claude Code
   claude
   # Now you can use all DRfold2 tools through natural language commands
   ```

### Quick Test Commands for Claude Code

Once installed, try these prompts in Claude Code:

```
# Tool discovery
"What tools are available from DRfold2? Give me a brief description of each."

# Basic structure prediction (mock mode for testing)
"Use predict_rna_structure on examples/data/test_sequence.fasta with use_mock=true"

# Job workflow test
"Submit an ensemble prediction job for examples/data/test_sequence.fasta with use_mock=true, then check its status"

# Complete RNA analysis workflow
"I have an RNA sequence in examples/data/test_sequence.fasta. Walk me through a complete analysis:
1. First validate the sequence
2. Then predict its structure
3. Finally refine the structure
Use mock mode for all steps."
```

## Manual Testing and Development

### Running the MCP Server Manually

```bash
# Activate environment (prefer mamba over conda)
mamba activate ./env  # or: conda activate ./env

# Start the MCP server in development mode
fastmcp dev src/server.py

# Or test tools directly
python -c "
from src.server import mcp
import asyncio
tools = asyncio.run(mcp.get_tools())
print(f'Found {len(tools)} tools: {list(tools)}')
"
```

### Integration Testing

Run automated tests to verify functionality:

```bash
# Run the component/workflow contract suite
python tests/simple_integration_test.py

# The command exits nonzero if any contract test fails.
```

## Troubleshooting

### Common Issues and Solutions

#### 1. Server Won't Start
```bash
# Check Python environment
which python
python --version

# Verify imports
python -c "from src.server import mcp; print('MCP server OK')"

# Check for missing dependencies
pip list | grep -E "fastmcp|loguru"
```

#### 2. Tools Not Found in Claude Code
```bash
# Verify server registration
claude mcp list | grep DRfold2

# Check server connection
claude mcp list
# Should show ✓ Connected next to DRfold2
```

#### 3. Model Download Issues
If you encounter SSL certificate errors during model download:
```bash
# Use mock mode for testing without models
# All tools support use_mock=true parameter
```

#### 4. Job Management Issues
```bash
# Check job directory
ls -la jobs/

# View recent job logs
tail -50 jobs/*/job.log

# Clear old jobs if needed
rm -rf jobs/old_job_id/
```

### Environment Verification

```bash
# Complete system check
python -c "
import sys
print(f'Python: {sys.version}')

try:
    import torch
    print(f'PyTorch: {torch.__version__}')
except ImportError:
    print('PyTorch: Not installed')

try:
    import numpy
    print(f'NumPy: {numpy.__version__}')
except ImportError:
    print('NumPy: Not installed')

try:
    import fastmcp
    print(f'FastMCP: {fastmcp.__version__}')
except ImportError:
    print('FastMCP: Not installed')

from pathlib import Path
mcp_root = Path.cwd()
if (mcp_root / 'src' / 'server.py').exists():
    print('✅ MCP server file found')
else:
    print('❌ MCP server file missing')

if (mcp_root / 'examples' / 'data' / 'test_sequence.fasta').exists():
    print('✅ Test data found')
else:
    print('❌ Test data missing')
"
```

## Production Notes

### Mock Mode vs Real Mode

- **Mock Mode** (`use_mock=true`):
  - Fast synthetic predictions for testing
  - No model weights required
  - Realistic structure outputs
  - Recommended for development

- **Real Mode** (`use_mock=false`):
  - Requires DRfold2 model weights (~1.3GB)
  - Full prediction accuracy
  - Longer execution times
  - Recommended for production

### Performance Expectations

| Operation | Mock Mode | Real Mode |
|-----------|-----------|-----------|
| Basic Prediction | <5 seconds | 30-120 seconds |
| Ensemble Prediction | <10 seconds | 15-45 minutes |
| Structure Refinement | <3 seconds | 5-30 minutes |
| Job Status Check | <1 second | <1 second |

### Resource Requirements

- **Memory**: 2-4GB for real mode, <1GB for mock mode
- **Storage**: 2GB for models + outputs
- **CPU**: Multi-core recommended for real mode
- **GPU**: Optional CUDA acceleration for faster predictions
python src/server.py

# Test the server components
python tests/test_mcp_tools.py
```

## Available Tools

### Quick Operations (Sync API)
These tools return results immediately:

| Tool | Description | Runtime |
|------|-------------|---------|
| `predict_rna_structure` | Basic RNA structure prediction | ~30 sec |
| `refine_rna_structure` | Structure refinement using molecular dynamics | ~30 sec |
| `run_model_inference` | Individual model inference analysis | ~40 sec |
| `validate_rna_fasta` | Validate RNA sequence files | < 1 sec |
| `get_example_data` | Get available test datasets | < 1 sec |

Model-generating tools accept an optional `device` argument with `cpu` or
`cuda`. The default is `cpu`; select `cuda` only on a CUDA-capable host.

### Long-Running Tasks (Submit API)
These tools return a job_id for tracking:

| Tool | Description | Runtime |
|------|-------------|---------|
| `submit_ensemble_prediction` | Multi-model ensemble prediction | 15-45 min |
| `submit_batch_rna_prediction` | Batch processing multiple sequences | Variable |
| `submit_comprehensive_analysis` | Complete analysis pipeline | 30+ min |

### Job Management
| Tool | Description |
|------|-------------|
| `get_job_status` | Check job progress |
| `get_job_result` | Get results when completed |
| `get_job_log` | View execution logs |
| `cancel_job` | Cancel running job |
| `list_jobs` | List all jobs |

Async jobs are bounded and confined by these environment variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `DRFOLD2_JOBS_DIR` | `./jobs` | Job metadata and log root |
| `DRFOLD2_OUTPUT_ROOT` | `./outputs` | Only resolved output destinations under this root are accepted |
| `DRFOLD2_MAX_CONCURRENT_JOBS` | `8` | Maximum simultaneously running jobs; additional jobs remain pending |
| `DRFOLD2_JOB_TIMEOUT_SECONDS` | `3600` | Per-job wall timeout before the process group is terminated |
| `DRFOLD2_MAX_LOG_BYTES` | `8388608` | Maximum bytes retained from each job's stdout/stderr |
| `DRFOLD2_MAX_LOG_RESPONSE_BYTES` | `1048576` | Maximum log bytes retained for one `get_job_log` response |
| `DRFOLD2_MAX_TAIL_LINES` | `10000` | Maximum accepted/returned tail-line count; `tail=0` means this bounded suffix |

Job members and output destinations are checked without following symlinks.
An `output_dir` that resolves outside `DRFOLD2_OUTPUT_ROOT` is rejected.

## Workflow Examples

### Quick Analysis (Sync)
```
Use predict_rna_structure with input_file "examples/data/test_sequence.fasta"
→ Returns structure immediately
```

### Long-Running Prediction (Async)
```
1. Submit: Use submit_ensemble_prediction with input_file "examples/data/test_sequence.fasta"
   → Returns: {"job_id": "abc123", "status": "submitted"}

2. Check: Use get_job_status with job_id "abc123"
   → Returns: {"status": "running", ...}

3. Get result: Use get_job_result with job_id "abc123"
   → Returns: {"status": "success", "result": {...}}
```

### Batch Processing
```
Use submit_batch_rna_prediction with input_files ["file1.fasta", "file2.fasta", "file3.fasta"]
→ Processes all files in a single job
```

## Claude Desktop Integration

Add to Claude Desktop config:
```json
{
  "mcpServers": {
    "DRfold2": {
      "command": "mamba",
      "args": ["run", "-p", "./env", "python", "src/server.py"]
    }
  }
}
```

### With fastmcp CLI
```bash
# Activate the environment
eval "$(mamba shell hook --shell bash)" && mamba activate ./env

# Install and run with fastmcp
fastmcp install claude-code src/server.py
python src/server.py
```

### Using @ References in Claude Code

In Claude Code, use `@` to reference files and directories for natural conversations:

| Reference | Description | Example Usage |
|-----------|-------------|---------------|
| `@examples/data/test_sequence.fasta` | Reference specific input file | "Use predict_rna_structure with @examples/data/test_sequence.fasta" |
| `@configs/default_config.json` | Reference configuration file | "Run with config from @configs/default_config.json" |
| `@results/` | Reference output directory | "Save results to @results/" |

#### Example Prompts with @ References

**Basic Structure Prediction:**
```
Use predict_rna_structure with input from @examples/data/test_sequence.fasta and save to results/prediction.pdb
```

**Ensemble Analysis with Configuration:**
```
Submit ensemble prediction for @examples/data/test_sequence.fasta using max_models 3
```

**Batch Processing:**
```
Process these files in batch:
- @examples/data/test_sequence.fasta
Save all outputs to @results/batch/
```

**Structure Refinement Pipeline:**
```
1. Predict structure from @examples/data/test_sequence.fasta
2. Then refine the resulting structure with 2000 steps
3. Save final result to @results/refined_structure.pdb
```

## Gemini CLI Integration

### Configuration

Add to `~/.gemini/settings.json`:

```json
{
  "mcpServers": {
    "DRfold2": {
      "command": "/home/xux/Desktop/NucleicMCP/NucleicMCP/tool-mcps/drfold2_mcp/env/bin/python",
      "args": ["/home/xux/Desktop/NucleicMCP/NucleicMCP/tool-mcps/drfold2_mcp/src/server.py"]
    }
  }
}
```

### Example Prompts for Gemini CLI

```bash
# Start Gemini CLI
gemini

# Example prompts (same syntax as Claude Code)
> What RNA structure prediction tools are available?
> Use predict_rna_structure with file examples/data/test_sequence.fasta
> Submit ensemble prediction for the test sequence with 4 models
> Check the status of job abc123
```

## Use Case Scripts

The four scripts are executable after `quick_setup.sh` has installed the pinned
DRfold2 source, model weights, Arena executable, and Python dependencies. The
refinement script requires a complete, chemically valid RNA PDB with compatible
terminal groups. Create the output directory once before running them:

```bash
mkdir -p results
```

| Script | Status | Description | Example Command |
|--------|--------|-------------|-----------------|
| `examples/use_case_1_basic_prediction.py` | Tested | Basic RNA structure prediction using one model | `./env/bin/python examples/use_case_1_basic_prediction.py --input examples/data/test_sequence.fasta --output results/basic` |
| `examples/use_case_2_ensemble_prediction.py` | Tested | Four-config ensemble prediction with clustering | `./env/bin/python examples/use_case_2_ensemble_prediction.py --input examples/data/test_sequence.fasta --output results/ensemble --max-models 3` |
| `examples/use_case_3_structure_refinement.py` | Tested with compatible PDB | OpenMM molecular dynamics refinement | `./env/bin/python examples/use_case_3_structure_refinement.py --input path/to/prepared_rna.pdb --output results/refined.pdb --steps 1000` |
| `examples/use_case_4_model_inference.py` | Tested | Individual model inference and analysis | `./env/bin/python examples/use_case_4_model_inference.py --input examples/data/test_sequence.fasta --model cfg_95 --analyze` |

### Execution Status

- **Environment Setup**: Complete; Python 3.11 and pinned dependencies install
  from `requirements.txt`.
- **Arena Compilation**: Complete; hosts without `clang++` can build with
  `MAKEFLAGS=CC=g++ make -C repo/DRfold2/Arena Arena`.
- **Model Download**: Complete; use the full model archive and its matching
  checksum as shown below.
- **Use Cases**: All four scripts were exercised with real model or structure
  inputs. Use Case 2 was validated with `--max-models 3`.
- **Contract Tests**: The complete contract suite exits nonzero on failure and
  is the authoritative local regression check.

## Demo Data

The `examples/data/` directory contains sample data for testing and demonstration:

| File | Description | Size | Use With |
|------|-------------|------|----------|
| `test_sequence.fasta` | Test RNA sequence (30 nucleotides): `UUGGGUUCCCUCACCCCAAUCAUAAAAAGG` | 36 bytes | All prediction tools |
| `cfg_for_folding.json` | Geometric optimization parameters for DRfold2 | 518 bytes | Structure refinement |
| `cfg_for_selection.json` | Model selection configuration parameters | 519 bytes | Ensemble prediction |

### Example Usage with Demo Data

**Quick Structure Prediction:**
```bash
# Using MCP tool (in Claude Code)
Use predict_rna_structure with input from @examples/data/test_sequence.fasta

# Using script directly
mamba run -p ./env python scripts/basic_prediction.py \
    --input examples/data/test_sequence.fasta \
    --output results/demo_structure.pdb \
    --use-mock
```

**Ensemble Analysis:**
```bash
# Using MCP tool (in Claude Code)
Submit ensemble prediction for @examples/data/test_sequence.fasta with max_models 3

# Using script directly
mamba run -p ./env python scripts/ensemble_prediction.py \
    --input examples/data/test_sequence.fasta \
    --output results/demo_ensemble \
    --max-models 3 \
    --use-mock
```

### Demo Data Origins
- `test_sequence.fasta`: Original DRfold2 test sequence from `repo/DRfold2/test/seq.fasta`
- `cfg_*.json`: Configuration templates extracted from DRfold2 optimization scripts
- All files verified for RNA sequence validity and proper formatting

## Installed Packages

Key packages installed in `./env`:
- torch=2.9.1+cu128
- numpy=2.4.0
- scipy=1.16.3
- biopython=1.86
- fastmcp=2.14.1
- loguru=0.7.3
- click=8.3.1
- pandas=2.3.3
- tqdm=4.67.1

Optional packages for structure refinement:
- openmm (install separately with conda/mamba)

## Directory Structure

```
./
├── README.md               # This file
├── env/                    # Main conda environment (Python 3.11)
├── src/                    # MCP server source code (to be implemented)
├── examples/               # Use case scripts and demo data
│   ├── use_case_1_basic_prediction.py
│   ├── use_case_2_ensemble_prediction.py
│   ├── use_case_3_structure_refinement.py
│   ├── use_case_4_model_inference.py
│   ├── data/               # Demo input data
│   │   ├── test_sequence.fasta      # Test RNA sequence
│   │   ├── cfg_for_folding.json     # Optimization parameters
│   │   └── cfg_for_selection.json   # Selection parameters
│   └── README.md           # Examples documentation
├── reports/                # Setup reports
│   ├── step3_environment.md
│   └── step3_use_cases.md
└── repo/                   # Original DRfold2 repository
    └── DRfold2/
        ├── DRfold_infer.py
        ├── cfg_95/         # Model configuration 1
        ├── cfg_96/         # Model configuration 2
        ├── cfg_97/         # Model configuration 3
        ├── cfg_99/         # Model configuration 4
        ├── model_hub/      # Downloaded model weights (~1.3GB)
        ├── Arena/          # Structure relaxation tool
        ├── PotentialFold/  # Optimization suite
        └── script/         # Utility scripts
```

## Features

### Core Capabilities
- **RNA Composite Language Model (RCLM)**: Enhanced co-evolutionary signal capture
- **Multi-Model Ensemble**: 4 different model configurations (cfg_95, cfg_96, cfg_97, cfg_99)
- **End-to-end Prediction**: Direct sequence to 3D structure prediction
- **Geometric Optimization**: FAPE loss with distance constraints
- **Structure Clustering**: Diverse conformation generation
- **Arena Relaxation**: Physics-based structure refinement

### Use Case Classifications
1. **Basic Prediction** (High Priority, Simple)
   - Single model inference
   - Fast processing (~2-5 minutes)
   - Good for initial structure assessment

2. **Ensemble Prediction** (High Priority, Medium)
   - Multi-model consensus
   - Clustering analysis
   - Diverse conformations (~10-20 minutes)

3. **Structure Refinement** (Medium Priority, Simple)
   - OpenMM molecular dynamics
   - AMBER force field
   - Energy minimization (~5-15 minutes)

4. **Model Analysis** (Low Priority, Simple)
   - Individual model testing
   - Raw prediction access
   - Research and development

### GPU Acceleration
All use cases support CUDA acceleration:
```bash
python examples/use_case_1_basic_prediction.py --device cuda
```

## Performance Benchmarks

Tested on the provided 30-nucleotide sequence:

| Use Case | CPU Time | GPU Time (if available) | Output |
|----------|----------|------------------------|--------|
| Basic Prediction | ~3-5 min | ~1-2 min | Single 3D structure |
| Ensemble (5 models) | ~15-25 min | ~5-10 min | 5 diverse structures |
| Structure Refinement | ~5-10 min | ~2-5 min | Refined structure |
| Model Inference | ~2-3 min | ~30 sec | Raw predictions |

## Troubleshooting

### Model Files Missing

If Python reports `Model directory not found`, the archive was not installed,
the archive/checksum pair did not match, or a transfer was interrupted.

1. **Install a local archive with its matching checksum**:

   ```bash
   DRFOLD2_MODEL_ARCHIVE=/path/to/model_hub.tar.gz \
   DRFOLD2_MODEL_MD5=<checksum-for-that-exact-archive> \
   bash quick_setup.sh
   ```

2. **Retry the official host without disabling TLS**:

   ```bash
   cd repo/DRfold2
   curl --fail --location --proto '=https' \
     --output model_hub.tar.gz \
     https://zhanggroup.org/DRfold2/res/model_hub.tar.gz
   sha256sum model_hub.tar.gz
   tar -xzvf model_hub.tar.gz
   ```

   If certificate validation fails, update the local CA bundle or network
   trust store and retry. Do not disable TLS verification.

3. **Use the author-recommended Kaggle mirror**:

   `https://www.kaggle.com/datasets/jaejohn/drfold2`

   Verified mirror archive: 1,256,386,639 bytes, MD5
   `6129d55397f1c5dd8604f90db59297d9`, SHA-256
   `8c1990526b0d5119429f1ed46db0dafacc614e6ea0a9158f27a30dd06263f0fd`.
   Download it through the Kaggle CLI or browser, then verify the hash:

   ```bash
   echo "6129d55397f1c5dd8604f90db59297d9  drfold2.zip" | md5sum -c -
   ```

4. **Contact the repository maintainers** if both the official host and mirror
   are unavailable.

**Required files** include `model_hub/cfg_95`, `cfg_96`, `cfg_97`, `cfg_99`,
and `model_hub/RCLM/epoch_67000`.

### Arena Compilation Failed
If structure relaxation fails:
```bash
cd repo/DRfold2/Arena
make clean
make Arena
```

### OpenMM Issues
For structure refinement problems:

**Issue**: OpenMM expects properly formatted biomolecular structures with terminal groups
```bash
ValueError: No template found for residue 61 (G). The atoms and bonds in the residue match G, but the set of externally bonded atoms is missing 1 O atom. Is the chain missing a terminal capping group?
```

**Solutions**:
1. **Check OpenMM Installation**:
   ```bash
   mamba run -p ./env python -c "import openmm; print('OpenMM working')"
   ```

2. **Reinstall if needed**:
   ```bash
   mamba install -p ./env -c conda-forge openmm --force-reinstall
   ```

3. **Use Compatible Structures**: OpenMM refinement requires properly capped RNA structures with 5' and 3' termini

### CUDA Problems
If GPU acceleration fails:
```bash
# Check PyTorch CUDA support
python -c "import torch; print(f'CUDA available: {torch.cuda.is_available()}')"
```

### Memory Issues
For large sequences or multiple models:
- Use CPU mode: `--device cpu`
- Reduce ensemble size: `--max-models 2`
- Process sequences individually

## Known Issues and Constraints

### Installation Dependencies

- **Arena compilation**: Requires `make` and a C++ compiler. The pinned Arena
  Makefile defaults to `clang++`; use `MAKEFLAGS=CC=g++` when only `g++` is
  available.
- **OpenMM**: Required for structure refinement but not for prediction.
- **Model weights**: The first setup needs the complete model archive
  (approximately 1.3 GB expanded).

### Runtime Limitations

- **OpenMM compatibility**: Refinement requires complete RNA residues and
  compatible terminal groups; incomplete structures fail closed.
- **Sequence length**: Very long sequences increase runtime and memory use.
- **Processing time**: Ensemble prediction is substantially slower than a
  single-model prediction, especially on CPU.
- **Container deployment**: The included Compose service is an audit-oriented
  deployment that mounts the host runtime and model checkout read-only.

## Notes

### Model Configurations
- **cfg_95, cfg_96, cfg_97, cfg_99**: Different training configurations optimized for various RNA types
- **Ensemble approach**: Combines predictions for better accuracy and confidence estimation
- **RCLM architecture**: Uses transformer-based language models for enhanced sequence understanding

### Output Formats
- **.pdb files**: Standard 3D structure format
- **.ret files**: DRfold2 internal format with geometric and energetic data
- **Clustering results**: Text files with conformation groupings

### Environment Variables
No variables are required for local use. Async job locations and resource limits
can be overridden with the variables listed under [Job Management](#job-management).

### Containerized Audit Deployment

The repository includes a minimal `Dockerfile.audit` and `compose.yaml` for a
network-disabled container deployment using the host runtime environment as a
read-only mount:

```bash
export DRFOLD2_RUNTIME=/data1024/macromnex/runtime/drfold2_mcp/env
export DRFOLD2_WORKTREE=/data1024/macromnex/tmp/drfold2_mcp/fix-worktree
export DRFOLD2_CONTAINER_WORK=/data1024/macromnex/evidence/drfold2_mcp/container-work
docker compose build
docker compose run --rm drfold2
```

The Compose service requests exactly GPU device `0`, disables networking, and
mounts source and runtime read-only. It is intended for local audit validation
rather than as a standalone image because the Python environment is supplied by
the host mount.

## Current Status Summary

### Working Components

- **Environment**: Python 3.11 environment with pinned dependencies and MCP
  server imports.
- **Models**: Official archive or author-recommended mirror, paired with the
  appropriate checksum.
- **Arena Tool**: Compiled executable for structure relaxation.
- **OpenMM**: Installed for compatible-RNA refinement.
- **MCP Tools**: Synchronous tools, bounded asynchronous jobs, job lifecycle
  operations, and stdio transport.
- **Use Case Scripts**: All four scripts exercised with real inputs.
- **Contract Tests**: Full local regression suite covering MCP, job, security,
  documentation, setup, and path contracts.

### Known Constraints

1. **Model archive required**: First-time setup needs the model weights.
2. **OpenMM input quality**: Refinement requires complete, compatible RNA PDBs.
3. **Compiler compatibility**: The Arena Makefile may need `MAKEFLAGS=CC=g++`.
4. **Container portability**: The included Compose file uses a host-mounted
   runtime rather than bundling a standalone image.

### Optional Next Steps

1. Build a standalone container image that bundles dependencies and models.
2. Expand scientific accuracy benchmarks beyond the included fixtures.
3. Revisit the pinned source/model hashes when upstream releases change.

### Citation
If you use DRfold2 in your research, please cite:
```bibtex
@article{li2025drfold2,
  title={Ab initio RNA structure prediction with composite language model and denoised end-to-end learning},
  author={Yang Li, Chenjie Feng, Xi Zhang, Yang Zhang.},
  journal={},
  year={2025}
}
```
