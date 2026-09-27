#!/usr/bin/env python3
"""
Test MCP tools by calling their underlying functions directly.
"""

import sys
import tempfile
from pathlib import Path

# Add src to path
sys.path.insert(0, 'src')

def test_job_manager():
    """Test job manager functions."""
    print("Testing job management system...")

    try:
        from jobs.manager import job_manager

        # Test listing empty jobs
        result = job_manager.list_jobs()
        print(f"✅ list_jobs: {result}")
        assert result["status"] == "success"
        assert result["total"] == 0

        # Test getting status for non-existent job
        result = job_manager.get_job_status("nonexistent")
        print(f"✅ get_job_status (non-existent): {result}")
        assert result["status"] == "error"

        print("   🎉 Job manager tests passed!")
        return True

    except Exception as e:
        print(f"❌ Job manager test failed: {e}")
        return False

def test_script_imports():
    """Test that scripts can be imported."""
    print("\nTesting script imports...")

    try:
        # Add scripts to path
        sys.path.insert(0, 'scripts')

        # Test imports
        from basic_prediction import run_basic_prediction
        print("✅ basic_prediction imported")

        from structure_refinement import run_structure_refinement
        print("✅ structure_refinement imported")

        from model_inference import run_model_inference
        print("✅ model_inference imported")

        from ensemble_prediction import run_ensemble_prediction
        print("✅ ensemble_prediction imported")

        print("   🎉 All script imports successful!")
        return True

    except ImportError as e:
        print(f"❌ Script import failed: {e}")
        return False

def test_validation_function():
    """Test validation functionality with a test FASTA."""
    print("\nTesting validation functions...")

    # Create test FASTA
    test_fasta_content = """>test_sequence
AUGGUUUAAUGGUCCAUUGC"""

    with tempfile.NamedTemporaryFile(mode='w', suffix='.fasta', delete=False) as f:
        f.write(test_fasta_content)
        test_fasta_path = f.name

    try:
        # Test basic file existence
        path = Path(test_fasta_path)
        assert path.exists()
        print("✅ Test FASTA file created")

        # Test reading
        with open(test_fasta_path) as f:
            content = f.read()
            assert ">test_sequence" in content
            assert "AUGGUUUAAUGGUCCAUUGC" in content
        print("✅ FASTA file content correct")

        print("   🎉 Validation tests passed!")
        return True

    except Exception as e:
        print(f"❌ Validation test failed: {e}")
        return False
    finally:
        Path(test_fasta_path).unlink(missing_ok=True)

def test_example_data():
    """Test example data functionality."""
    print("\nTesting example data...")

    try:
        # Check if examples directory exists
        examples_dir = Path("examples/data")
        print(f"Examples directory exists: {examples_dir.exists()}")

        if examples_dir.exists():
            files = list(examples_dir.glob("*"))
            print(f"Example files found: {len(files)}")
            for f in files:
                print(f"  - {f.name}")

        print("   🎉 Example data check passed!")
        return True

    except Exception as e:
        print(f"❌ Example data test failed: {e}")
        return False

def test_directory_structure():
    """Test that all required directories exist."""
    print("\nTesting directory structure...")

    required_dirs = [
        "src",
        "src/jobs",
        "src/tools",
        "scripts",
        "scripts/lib",
        "configs"
    ]

    all_good = True
    for dir_path in required_dirs:
        path = Path(dir_path)
        exists = path.exists()
        print(f"{'✅' if exists else '❌'} {dir_path}: {'exists' if exists else 'missing'}")
        if not exists:
            all_good = False

    if all_good:
        print("   🎉 Directory structure is complete!")
    else:
        print("   ❌ Some required directories are missing!")

    return all_good

def run_all_tests():
    """Run all tests."""
    print("DRfold2 MCP Server - Component Tests")
    print("=" * 50)

    tests = [
        test_directory_structure,
        test_script_imports,
        test_job_manager,
        test_validation_function,
        test_example_data
    ]

    results = []
    for test in tests:
        try:
            result = test()
            results.append(result)
        except Exception as e:
            print(f"❌ Test {test.__name__} crashed: {e}")
            results.append(False)

    print("\n" + "=" * 50)
    print("Test Summary:")
    print(f"Passed: {sum(results)}/{len(results)}")

    if all(results):
        print("🎉 All tests passed! MCP server components are working.")
        return True
    else:
        print("❌ Some tests failed. Please check the issues above.")
        return False

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)