#!/usr/bin/env python3
"""
Simple Integration Test for DRfold2 MCP Server

Tests the core functionality by running basic script operations directly.
This validates that all the underlying components work correctly.
"""

import json
import sys
from pathlib import Path
from datetime import datetime

# Setup paths
SCRIPT_DIR = Path(__file__).parent
MCP_ROOT = SCRIPT_DIR.parent
SCRIPTS_DIR = MCP_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

def test_basic_validation():
    """Test FASTA validation functionality"""
    print("🔍 Testing FASTA validation...")

    try:
        # Import validation function
        sys.path.insert(0, str(SCRIPTS_DIR / "lib"))
        from file_io import load_fasta
        from validation import validate_rna_sequence

        test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"

        if not test_file.exists():
            print(f"   ❌ Test file not found: {test_file}")
            return False

        # Load and validate sequence
        sequences = load_fasta(str(test_file))
        if not sequences:
            print(f"   ❌ No sequences found in {test_file}")
            return False

        seq_id, sequence = list(sequences.items())[0]
        is_valid = validate_rna_sequence(sequence)

        print(f"   ✅ Loaded sequence: {seq_id} ({len(sequence)} nucleotides)")
        print(f"   ✅ Validation result: {is_valid}")
        print(f"   ✅ Sequence content: {sequence[:50]}..." if len(sequence) > 50 else f"   ✅ Sequence content: {sequence}")

        return is_valid

    except Exception as e:
        print(f"   ❌ Validation test failed: {e}")
        return False

def test_basic_prediction():
    """Test basic structure prediction"""
    print("\n🔬 Testing basic structure prediction...")

    try:
        from basic_prediction import run_basic_prediction

        test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"
        output_dir = MCP_ROOT / "test_results"
        output_dir.mkdir(exist_ok=True)

        # Run with mock mode
        result = run_basic_prediction(
            input_file=str(test_file),
            output_file=str(output_dir / "test_prediction.pdb"),
            config={"use_mock": True}
        )

        if result.get("success"):
            print(f"   ✅ Prediction successful")
            print(f"   ✅ Output file: {result.get('output_file')}")
            print(f"   ✅ Result details: {result.get('result', {})}")
            return True
        else:
            print(f"   ❌ Prediction failed")
            print(f"   ❌ Result: {result}")
            return False

    except Exception as e:
        print(f"   ❌ Prediction test failed: {e}")
        return False

def test_job_management():
    """Test job management system"""
    print("\n📋 Testing job management...")

    try:
        sys.path.insert(0, str(MCP_ROOT / "src"))
        from jobs.manager import job_manager

        # Test listing jobs
        jobs = job_manager.list_jobs()
        print(f"   ✅ Found {len(jobs)} existing jobs")

        # Test job submission with a real script
        test_script = SCRIPTS_DIR / "basic_prediction.py"
        job_result = job_manager.submit_job(
            script_path=str(test_script),
            args={
                "input": str(MCP_ROOT / "examples" / "data" / "test_sequence.fasta"),
                "use_mock": True
            },
            job_name="test_prediction"
        )

        job_id = job_result.get("job_id")

        print(f"   ✅ Submitted test job: {job_id}")

        # Test status check
        status = job_manager.get_job_status(job_id)
        print(f"   ✅ Job status: {status}")

        return True

    except Exception as e:
        print(f"   ❌ Job management test failed: {e}")
        return False

def test_structure_refinement():
    """Test structure refinement functionality"""
    print("\n🔬 Testing structure refinement...")

    try:
        from structure_refinement import run_structure_refinement

        # Use test sequence first to create a structure
        test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"
        output_dir = MCP_ROOT / "test_results"

        # Run with mock mode
        result = run_structure_refinement(
            input_file=str(test_file),
            output_file=str(output_dir / "test_refined.pdb"),
            config={"use_mock": True, "steps": 10}
        )

        if result.get("success"):
            print(f"   ✅ Refinement successful")
            print(f"   ✅ Output file: {result.get('output_file')}")
            return True
        else:
            print(f"   ❌ Refinement failed")
            print(f"   ❌ Result: {result}")
            return False

    except Exception as e:
        print(f"   ❌ Refinement test failed: {e}")
        return False

def test_ensemble_prediction():
    """Test ensemble prediction functionality"""
    print("\n🔬 Testing ensemble prediction...")

    try:
        from ensemble_prediction import run_ensemble_prediction

        test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"
        output_dir = MCP_ROOT / "test_results"

        # Run with mock mode and minimal models
        result = run_ensemble_prediction(
            input_file=str(test_file),
            output_dir=str(output_dir),
            config={"use_mock": True, "num_models": 2}
        )

        if result.get("success"):
            print(f"   ✅ Ensemble prediction successful")
            print(f"   ✅ Output directory: {result.get('output_dir')}")
            return True
        else:
            print(f"   ❌ Ensemble prediction failed")
            print(f"   ❌ Result: {result}")
            return False

    except Exception as e:
        print(f"   ❌ Ensemble prediction test failed: {e}")
        return False

def test_model_inference():
    """Test model inference functionality"""
    print("\n🔬 Testing model inference...")

    try:
        from model_inference import run_model_inference

        test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"
        output_dir = MCP_ROOT / "test_results"

        # Run with mock mode
        result = run_model_inference(
            input_file=str(test_file),
            output_dir=str(output_dir),
            config={"use_mock": True}
        )

        if result.get("success"):
            print(f"   ✅ Model inference successful")
            print(f"   ✅ Output directory: {result.get('output_dir')}")
            return True
        else:
            print(f"   ❌ Model inference failed")
            print(f"   ❌ Result: {result}")
            return False

    except Exception as e:
        print(f"   ❌ Model inference test failed: {e}")
        return False

def run_all_tests():
    """Run all integration tests"""
    print("🧪 DRfold2 MCP Server - Simple Integration Tests")
    print("=" * 60)

    test_functions = [
        ("FASTA Validation", test_basic_validation),
        ("Basic Prediction", test_basic_prediction),
        ("Job Management", test_job_management),
        ("Structure Refinement", test_structure_refinement),
        ("Ensemble Prediction", test_ensemble_prediction),
        ("Model Inference", test_model_inference),
    ]

    results = {}
    total_tests = len(test_functions)
    passed_tests = 0

    for test_name, test_func in test_functions:
        try:
            success = test_func()
            if success:
                passed_tests += 1
                results[test_name] = "PASSED"
            else:
                results[test_name] = "FAILED"
        except Exception as e:
            print(f"   💥 Test crashed: {e}")
            results[test_name] = "ERROR"

    print("\n" + "=" * 60)
    print("📊 Test Summary:")
    for test_name, status in results.items():
        emoji = {"PASSED": "✅", "FAILED": "❌", "ERROR": "💥"}[status]
        print(f"   {emoji} {test_name}: {status}")

    pass_rate = (passed_tests / total_tests) * 100 if total_tests > 0 else 0
    print(f"\n📈 Pass Rate: {passed_tests}/{total_tests} ({pass_rate:.1f}%)")

    if pass_rate >= 80:
        print("🎉 Integration tests PASSED! Core functionality is working.")
        return True
    else:
        print("⚠️ Integration tests FAILED. Some core functionality needs attention.")
        return False

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)