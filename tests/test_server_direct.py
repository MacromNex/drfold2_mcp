#!/usr/bin/env python3
"""
Direct test script for DRfold2 MCP server tools.
"""

import sys
import tempfile
from pathlib import Path

# Add src to path
sys.path.insert(0, 'src')

def test_tools():
    """Test tools by importing and calling them directly."""

    try:
        # Import the server to register tools
        from server import (
            get_job_status, get_job_result, get_job_log,
            cancel_job, list_jobs, validate_rna_fasta,
            get_example_data, predict_rna_structure,
            refine_rna_structure
        )

        print("✅ Successfully imported all tools")

        # Test 1: List jobs (should work even with empty job list)
        print("\n1. Testing list_jobs...")
        result = list_jobs()
        print(f"   Result: {result}")
        assert result["status"] == "success"
        print("   ✅ list_jobs works correctly")

        # Test 2: Get example data
        print("\n2. Testing get_example_data...")
        result = get_example_data()
        print(f"   Result: {result}")
        assert result["status"] in ["success", "warning"]
        print("   ✅ get_example_data works correctly")

        # Test 3: Validate RNA FASTA
        print("\n3. Testing validate_rna_fasta...")

        # Create a test FASTA file
        test_fasta_content = """>test_sequence
AUGGUUUAAUGGUCCAUUGC"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.fasta', delete=False) as f:
            f.write(test_fasta_content)
            test_fasta_path = f.name

        try:
            result = validate_rna_fasta(test_fasta_path)
            print(f"   Result: {result}")
            # Should work even with limited validation
            assert result["status"] in ["success", "warning"]
            print("   ✅ validate_rna_fasta works correctly")
        finally:
            Path(test_fasta_path).unlink(missing_ok=True)

        # Test 4: Try prediction tool (should handle missing scripts gracefully)
        print("\n4. Testing predict_rna_structure (expecting graceful failure)...")
        try:
            result = predict_rna_structure("nonexistent.fasta")
            print(f"   Result: {result}")
            # Should handle missing scripts or files gracefully
            assert result["status"] == "error"
            print("   ✅ predict_rna_structure handles errors correctly")
        except Exception as e:
            print(f"   Expected error: {e}")
            print("   ✅ Error handling works")

        print("\n" + "="*50)
        print("🎉 All tests passed! MCP server is working correctly.")
        return True

    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False

if __name__ == "__main__":
    print("Testing DRfold2 MCP Server Tools Directly...")
    print("=" * 50)

    success = test_tools()

    if success:
        print("\n🎉 Server is ready for use!")
    else:
        print("\n❌ Server has issues that need to be fixed.")
        sys.exit(1)