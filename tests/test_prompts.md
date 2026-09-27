# DRfold2 MCP Server Test Prompts

## Overview

This document contains comprehensive test prompts for validating the DRfold2 MCP server integration with Claude Code. The tests are organized by tool category and complexity.

## Tool Discovery Tests

### Prompt 1: List All Available Tools
```
What MCP tools are available from DRfold2? Give me a brief description of each tool and organize them by category.
```

**Expected Response:**
- Should list all 13 tools
- Should organize by Job Management, Sync Tools, Submit Tools, and Utility
- Should include brief descriptions

### Prompt 2: Get Detailed Tool Information
```
Explain how to use the predict_rna_structure tool, including all required and optional parameters. What formats does it accept?
```

**Expected Response:**
- Detailed parameter list
- File format requirements
- Expected runtime
- Output description

### Prompt 3: Example Data Information
```
What example data is available for testing? Show me the details using the get_example_data tool.
```

**Expected Response:**
- List of available test files
- File descriptions and sizes
- Usage recommendations

## Synchronous Tool Tests

### Prompt 4: Basic RNA Structure Prediction
```
Use the predict_rna_structure tool with input_file 'examples/data/test_sequence.fasta'. Use mock mode since we don't have model weights installed.
```

**Expected Behavior:**
- Tool executes within 30 seconds
- Returns structured result with prediction metrics
- Creates output files in results/ directory
- Shows mock data clearly labeled

### Prompt 5: RNA Structure Refinement
```
Use refine_rna_structure on examples/data/test_sequence.fasta with use_mock=true and steps=100 for a quick test.
```

**Expected Behavior:**
- Executes refinement simulation
- Returns energy metrics and RMSD values
- Creates refined PDB structure file

### Prompt 6: Model Inference Analysis
```
Run run_model_inference on examples/data/test_sequence.fasta with use_mock=true and show me the detailed analysis results.
```

**Expected Behavior:**
- Returns model confidence scores
- Shows structural metrics
- Provides analysis summary

### Prompt 7: FASTA Validation
```
Validate the RNA sequence in examples/data/test_sequence.fasta using validate_rna_fasta.
```

**Expected Behavior:**
- Validates sequence format
- Checks RNA nucleotides
- Reports sequence statistics

### Prompt 8: Error Handling - Invalid File
```
Try running predict_rna_structure with input_file '/nonexistent/file.fasta' and show me how errors are handled.
```

**Expected Behavior:**
- Clear error message about missing file
- Structured error response
- No server crash

### Prompt 9: Error Handling - Invalid Parameters
```
Run refine_rna_structure with invalid parameters like steps=-5 and see what error handling looks like.
```

**Expected Behavior:**
- Parameter validation errors
- Clear guidance on valid values
- Structured error format

## Submit API (Long-Running Tasks) Tests

### Prompt 10: Submit Ensemble Prediction
```
Submit an ensemble prediction job using submit_ensemble_prediction with input_file='examples/data/test_sequence.fasta' and use_mock=true.
```

**Expected Behavior:**
- Returns job_id immediately
- Status shows "submitted" or "running"
- Provides tracking instructions

### Prompt 11: Check Job Status
```
Check the status of job {job_id_from_prompt_10} using get_job_status.
```

**Expected Behavior:**
- Shows current job status (running/completed/failed)
- Includes timestamps
- Shows progress information if available

### Prompt 12: Get Job Results
```
Get the results for the completed ensemble job {job_id_from_prompt_10} using get_job_result.
```

**Expected Behavior:**
- Returns complete results once job finished
- Structured output with all metrics
- File paths to generated outputs

### Prompt 13: View Job Logs
```
Show me the last 30 lines of logs for job {job_id_from_prompt_10} using get_job_log with tail=30.
```

**Expected Behavior:**
- Returns recent log entries
- Shows execution progress
- Any errors or warnings

### Prompt 14: List All Jobs
```
List all jobs with their current status using list_jobs.
```

**Expected Behavior:**
- Shows all submitted jobs
- Current status for each
- Job submission timestamps

### Prompt 15: Submit Batch Processing
```
Submit a batch RNA prediction job with input_files=['examples/data/test_sequence.fasta'] and max_sequences=1 using submit_batch_rna_prediction.
```

**Expected Behavior:**
- Accepts file list
- Returns batch job ID
- Handles multiple inputs appropriately

### Prompt 16: Submit Comprehensive Analysis
```
Submit a comprehensive analysis for examples/data/test_sequence.fasta with use_mock=true using submit_comprehensive_analysis.
```

**Expected Behavior:**
- Starts complete analysis pipeline
- Long-running job (would be >10 min in real mode)
- Multiple analysis stages

### Prompt 17: Cancel Job (if applicable)
```
Submit a long job and then cancel it using cancel_job to test the cancellation mechanism.
```

**Expected Behavior:**
- Job gets cancelled successfully
- Status changes to "cancelled"
- Proper cleanup occurs

## Batch Processing Tests

### Prompt 18: Process Multiple Files
```
Create a mock scenario where we process 3 copies of the test file using batch processing. Show how batch jobs handle multiple inputs.
```

**Expected Behavior:**
- Handles multiple file inputs
- Shows progress across all files
- Consolidates results appropriately

### Prompt 19: Batch Status Monitoring
```
Submit a batch job and then monitor its progress by checking status multiple times until completion.
```

**Expected Behavior:**
- Status updates show batch progress
- Individual file progress if available
- Final consolidated results

## Real-World End-to-End Scenarios

### Prompt 20: Complete RNA Analysis Pipeline
```
I have an RNA sequence in examples/data/test_sequence.fasta. Walk me through a complete analysis:
1. First validate the sequence
2. Then run basic structure prediction
3. Refine the predicted structure
4. Finally run model inference analysis
Use mock mode for all steps.
```

**Expected Behavior:**
- Executes full workflow sequentially
- Each step uses output from previous
- Comprehensive final report
- All intermediate files preserved

### Prompt 21: Comparative Analysis
```
Run both basic prediction and ensemble prediction on the same sequence examples/data/test_sequence.fasta with mock mode, then compare the results.
```

**Expected Behavior:**
- Runs both prediction methods
- Shows differences in results
- Compares confidence scores and metrics
- Recommends which to use when

### Prompt 22: Error Recovery Workflow
```
Submit an ensemble prediction job. If it fails, show me the error log and suggest what might be wrong based on the log contents.
```

**Expected Behavior:**
- Handles job failures gracefully
- Provides diagnostic information
- Suggests corrective actions
- Maintains system stability

### Prompt 23: Long-Running Job Management
```
Submit a comprehensive analysis job, check its status every minute for 5 minutes, then show me how to monitor long-running jobs effectively.
```

**Expected Behavior:**
- Demonstrates job monitoring patterns
- Shows progress tracking
- Provides estimated completion times
- Handles long waits appropriately

### Prompt 24: Resource Management
```
Submit multiple jobs and show how the system handles concurrent job execution and resource management.
```

**Expected Behavior:**
- Manages multiple concurrent jobs
- Shows job queuing if applicable
- Resource utilization information
- No system overload

### Prompt 25: Data Format Validation
```
Test the system with various RNA sequence formats and invalid inputs to verify robust input validation.
```

**Expected Behavior:**
- Validates FASTA format strictly
- Rejects invalid nucleotide characters
- Handles empty or malformed files
- Provides helpful error messages

## Performance and Reliability Tests

### Prompt 26: Mock Mode vs Real Mode Comparison
```
Explain the differences between mock mode and real mode operation. What should I expect from each?
```

**Expected Behavior:**
- Clear explanation of mock vs real
- Performance differences
- When to use each mode
- Limitations of mock mode

### Prompt 27: System Limits Testing
```
What are the system limits for file sizes, sequence lengths, and concurrent jobs? Test with edge cases.
```

**Expected Behavior:**
- Clear documentation of limits
- Graceful handling of oversized inputs
- Appropriate error messages
- System stability maintained

### Prompt 28: Integration Verification
```
Verify that all MCP tools are working correctly by running a quick test of each tool category.
```

**Expected Behavior:**
- Tests each tool category
- Confirms all tools are operational
- Reports any issues found
- Overall system health check

## Troubleshooting Tests

### Prompt 29: Common Issues Simulation
```
Simulate common issues like missing files, invalid sequences, and network problems to test error handling.
```

**Expected Behavior:**
- Robust error handling
- Clear diagnostic messages
- Recovery suggestions
- System maintains stability

### Prompt 30: Configuration Verification
```
Verify that the MCP server configuration is correct and all dependencies are available.
```

**Expected Behavior:**
- Confirms server setup
- Validates dependencies
- Checks file permissions
- Reports configuration status

---

## Test Execution Notes

### Before Running Tests:
1. Ensure DRfold2 MCP server is registered with Claude Code
2. Verify example data files exist in examples/data/
3. Confirm test/results directories are writable
4. Use mock mode for testing when model weights aren't available

### Success Criteria:
- All sync tools execute in <30 seconds
- Submit API jobs track status correctly
- Error handling is robust and informative
- File I/O operations work correctly
- Job management functions operate properly
- Mock mode produces realistic test data

### Common Issues:
- SSL certificate issues with model download
- File permission problems in results directory
- Path resolution issues with relative vs absolute paths
- Memory limitations with large sequences

### Expected Test Outcomes:
- ✅ Sync tools: All 4 tools work correctly
- ✅ Submit API: Full job lifecycle works
- ✅ Job management: All 5 tools operational
- ✅ Error handling: Graceful failure modes
- ✅ File operations: FASTA validation works
- ✅ Mock mode: Realistic synthetic data

### Notes:
- Use mock mode for testing to avoid SSL/model issues
- All tools should handle both relative and absolute file paths
- Job logs should provide clear execution details
- Results should be saved in organized directory structure
- System should remain responsive during long operations