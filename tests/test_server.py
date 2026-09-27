#!/usr/bin/env python3
"""
Simple test script for the DRfold2 MCP server.
"""

import subprocess
import json
import tempfile
from pathlib import Path

def test_basic_tools():
    """Test basic tools functionality."""

    # Create a test FASTA file
    test_fasta_content = """>test_sequence
AUGGUUUAAUGGUCCAUUGC"""

    with tempfile.NamedTemporaryFile(mode='w', suffix='.fasta', delete=False) as f:
        f.write(test_fasta_content)
        test_fasta_path = f.name

    try:
        print("Testing validate_rna_fasta tool...")

        # Test the validation tool
        cmd = [
            "mamba", "run", "-p", "./env",
            "python", "-c",
            f"""
import sys
sys.path.insert(0, 'src')
from server import mcp

# Test validate_rna_fasta
result = mcp.call_tool('validate_rna_fasta', {{'file_path': '{test_fasta_path}'}})
print('Validation result:', result)
"""
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        print("STDOUT:", result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr)
        print("Return code:", result.returncode)

    finally:
        # Cleanup
        Path(test_fasta_path).unlink(missing_ok=True)

def test_list_jobs():
    """Test job listing functionality."""
    print("\nTesting list_jobs tool...")

    cmd = [
        "mamba", "run", "-p", "./env",
        "python", "-c",
        """
import sys
sys.path.insert(0, 'src')
from server import mcp

# Test list_jobs
result = mcp.call_tool('list_jobs', {})
print('List jobs result:', result)
"""
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    print("STDOUT:", result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    print("Return code:", result.returncode)

def test_get_example_data():
    """Test get_example_data tool."""
    print("\nTesting get_example_data tool...")

    cmd = [
        "mamba", "run", "-p", "./env",
        "python", "-c",
        """
import sys
sys.path.insert(0, 'src')
from server import mcp

# Test get_example_data
result = mcp.call_tool('get_example_data', {})
print('Example data result:', result)
"""
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    print("STDOUT:", result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    print("Return code:", result.returncode)

if __name__ == "__main__":
    print("Testing DRfold2 MCP Server...")
    print("=" * 50)

    test_list_jobs()
    test_get_example_data()
    test_basic_tools()

    print("\n" + "=" * 50)
    print("Testing completed!")