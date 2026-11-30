# DRfold2 MCP

**Ab initio RNA 3D structure prediction from sequence via Docker**

An MCP (Model Context Protocol) server for [DRfold2](https://github.com/leeyang/DRfold2), which predicts RNA 3D structures using the RNA Composite Language Model (RCLM) with end-to-end learning. The model weights and the Arena refinement binary are baked into the image. Core capabilities:
- Predict RNA 3D structure (PDB) from a FASTA sequence
- Run individual DRfold2 model configurations (cfg_95, cfg_96, cfg_97, cfg_99)
- Refine structures with molecular dynamics
- Validate RNA FASTA files
- Submit ensemble, batch, and comprehensive analyses as background jobs (currently affected by known issues, see Troubleshooting)

## Quick Start with Docker

### Approach 1: Pull Pre-built Image from GitHub
```bash
docker pull ghcr.io/macromnex/drfold2_mcp:latest
claude mcp add drfold2 -- docker run -i --rm --user `id -u`:`id -g` -v `pwd`:`pwd` ghcr.io/macromnex/drfold2_mcp:latest
```

### Approach 2: Build Docker Image Locally
```bash
git clone https://github.com/MacromNex/drfold2_mcp.git
cd drfold2_mcp
docker build -t drfold2_mcp:latest .
claude mcp add drfold2 -- docker run -i --rm --user `id -u`:`id -g` -v `pwd`:`pwd` drfold2_mcp:latest
```

**Note:** Run from your project directory; `` `pwd` `` is mounted so the server can read your inputs and write outputs.
Use absolute paths under that directory for input and output files.

**Docker notes:** The DRfold2 weights (`model_hub/`: RCLM language model + cfg_95/96/97/99 checkpoints, ~1.4 GB) and the Arena refinement binary are baked into the image. The MCP scripts run DRfold2 on CPU (the device is fixed to `cpu` in the scripts), so no GPU flags are needed; a 30-nt prediction takes about 3 minutes.

**Requirements:**
- Docker
- Claude Code installed
- Git (for Approach 2, to clone the repository)

**About the Docker Flags:**
- `-i` — Interactive mode for Claude Code
- `--rm` — Automatically remove container after exit
- `` --user `id -u`:`id -g` `` — Runs the container as your current user, so output files are owned by you (not root)
- `-v` — Mounts your project directory so the container can access your data

---

## Verify Installation

After adding the MCP server, you can verify it's working:

```bash
# List registered MCP servers
claude mcp list

# You should see 'drfold2' in the output
```

In Claude Code, you can now use all 13 DRfold2 tools:
- `predict_rna_structure` — Predict RNA 3D structure from FASTA sequence using DRfold2 (fast operation)
- `refine_rna_structure` — Refine RNA structure using molecular dynamics (fast operation)
- `run_model_inference` — Run inference with individual DRfold2 models (fast operation)
- `submit_ensemble_prediction` — Submit ensemble RNA structure prediction for background processing (*known issue, see Troubleshooting*)
- `submit_batch_rna_prediction` — Submit batch RNA structure prediction for multiple sequences (*known issue, see Troubleshooting*)
- `submit_comprehensive_analysis` — Submit comprehensive RNA analysis pipeline for background processing (*known issue, see Troubleshooting*)
- `validate_rna_fasta` — Validate RNA FASTA file format and sequence content
- `get_example_data` — Get information about available example datasets for testing
- `get_job_status` — Get the status of a submitted job
- `get_job_result` — Get the results of a completed job
- `get_job_log` — Get log output from a running or completed job
- `cancel_job` — Cancel a running job
- `list_jobs` — List all submitted jobs

---

## Next Steps

- **Detailed documentation**: See [detail.md](detail.md) for comprehensive guides on:
  - Local conda environment setup (alternative to Docker)
  - Claude Code, Claude Desktop, and Gemini CLI integration
  - Manual testing, environment verification, and production notes (mock vs real mode)
  - Use case scripts and demo data
  - Model configurations, output formats, and performance benchmarks
  - Troubleshooting (model weights, Arena, OpenMM) and known issues

---

## Usage Examples

Once registered, you can use the DRfold2 tools directly in Claude Code. Here are some common workflows:

### Example 1: RNA Structure Prediction

```
I have an RNA sequence in /path/to/rna.fasta. Can you predict its 3D structure using predict_rna_structure and save the PDB to /path/to/results/rna_structure.pdb?
```

### Example 2: Prediction with a Specific Model Configuration

```
Use predict_rna_structure on /path/to/hairpin.fasta with model_config cfg_97, save the result to /path/to/results/hairpin_cfg97.pdb, and summarize the number of residues and atoms in the output.
```

### Example 3: Comparing Model Configurations

```
Predict the structure of the RNA in /path/to/aptamer.fasta twice with predict_rna_structure, once with cfg_95 and once with cfg_99, saving to /path/to/results/aptamer_cfg95.pdb and /path/to/results/aptamer_cfg99.pdb.
```

---

## Troubleshooting

**Docker not found?**
```bash
docker --version  # Install Docker if missing
```

**Claude Code not found?**
```bash
# Install Claude Code
npm install -g @anthropic-ai/claude-code
```

**Prediction is slow?**
- DRfold2 runs on CPU in this image (the device is fixed to `cpu` in the scripts). A 30-nt prediction takes about 3 minutes, and runtime grows with sequence length; sequences under 200 nt work best.

**Submit tools (`submit_ensemble_prediction`, `submit_batch_rna_prediction`, `submit_comprehensive_analysis`) fail?**
- Known issue: these jobs fail because of command-line argument mismatches between the job manager and the scripts, and the ensemble script writes a placeholder PDB. Use `predict_rna_structure` for now.

**Output PDB is missing after the session?**
- Without an absolute `output_file` under your mounted project directory, outputs are written inside the container and lost when it exits. Note that `predict_rna_structure` returns the raw end-to-end model (coarse-grained P/C4'/N1 atoms) without DRfold2's selection and Arena refinement steps.

---

## License

Based on [DRfold2](https://github.com/leeyang/DRfold2) — MIT License
