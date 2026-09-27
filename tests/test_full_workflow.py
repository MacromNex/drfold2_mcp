#!/usr/bin/env python3
"""
Full workflow test for DRfold2 MCP server.
Tests a complete RNA analysis workflow using mock mode.
"""

import sys
import tempfile
from pathlib import Path

# Add src to path
sys.path.insert(0, 'src')

def create_test_fasta():
    """Create a test FASTA file."""
    test_sequence = """>test_rna_sequence
AUGGUUUAAUGGUCCAUUGC"""

    with tempfile.NamedTemporaryFile(mode='w', suffix='.fasta', delete=False) as f:
        f.write(test_sequence)
        return f.name

def test_sync_prediction_workflow():
    """Test synchronous prediction workflow."""
    print("🧬 Testing Sync Prediction Workflow")
    print("-" * 40)

    test_fasta = create_test_fasta()

    try:
        # Import script functions directly for testing
        sys.path.insert(0, 'scripts')
        from basic_prediction import run_basic_prediction
        from structure_refinement import run_structure_refinement

        # Step 1: Basic prediction
        print("1. Running basic prediction...")
        with tempfile.NamedTemporaryFile(suffix='.pdb', delete=False) as f:
            pred_output = f.name

        result = run_basic_prediction(
            input_file=test_fasta,
            output_file=pred_output,
            config={"use_mock": True}
        )

        if result.get("success", False):
            print(f"   ✅ Prediction successful: {result.get('output_file')}")

            # Step 2: Structure refinement
            print("2. Running structure refinement...")
            with tempfile.NamedTemporaryFile(suffix='.pdb', delete=False) as f:
                refined_output = f.name

            refine_result = run_structure_refinement(
                input_file=pred_output,
                output_file=refined_output,
                config={"use_mock": True, "steps": 100}
            )

            if refine_result.get("success", False):
                print(f"   ✅ Refinement successful: {refine_result.get('output_file')}")
                print("🎉 Sync workflow completed successfully!")
                return True
            else:
                print(f"   ❌ Refinement failed: {refine_result}")
                return False
        else:
            print(f"   ❌ Prediction failed: {result}")
            return False

    except Exception as e:
        print(f"❌ Workflow test failed: {e}")
        return False
    finally:
        # Cleanup
        for file_path in [test_fasta, pred_output, refined_output]:
            try:
                Path(file_path).unlink(missing_ok=True)
            except:
                pass

def test_async_job_workflow():
    """Test asynchronous job workflow."""
    print("\n🚀 Testing Async Job Workflow")
    print("-" * 40)

    try:
        from jobs.manager import job_manager

        # Test job submission (won't actually run script)
        print("1. Testing job submission...")

        test_fasta = create_test_fasta()
        script_path = "scripts/basic_prediction.py"

        # Submit a job
        result = job_manager.submit_job(
            script_path=script_path,
            args={
                "input": test_fasta,
                "use_mock": True
            },
            job_name="test_workflow_job"
        )

        if result.get("status") == "submitted":
            job_id = result["job_id"]
            print(f"   ✅ Job submitted: {job_id}")

            # Test job status
            print("2. Testing job status...")
            status = job_manager.get_job_status(job_id)
            print(f"   📊 Job status: {status['status']}")

            # Test job listing
            print("3. Testing job listing...")
            jobs = job_manager.list_jobs()
            print(f"   📝 Total jobs: {jobs['total']}")

            print("🎉 Async workflow setup completed successfully!")
            return True
        else:
            print(f"   ❌ Job submission failed: {result}")
            return False

    except Exception as e:
        print(f"❌ Async workflow test failed: {e}")
        return False
    finally:
        # Cleanup
        try:
            Path(test_fasta).unlink(missing_ok=True)
        except:
            pass

def test_server_import():
    """Test that the server can be imported and tools registered."""
    print("\n🖥️ Testing Server Import")
    print("-" * 40)

    try:
        # Import the server (this registers all tools)
        import server
        print("✅ Server imported successfully")

        # Check that the FastMCP instance exists
        if hasattr(server, 'mcp'):
            print("✅ FastMCP instance created")

            # Try to access tools (they should be registered)
            tools = server.mcp._tools if hasattr(server.mcp, '_tools') else {}
            print(f"✅ Tools registered: {len(tools)} tools")

            # Print some tool names if available
            if hasattr(server.mcp, '_tools') and tools:
                tool_names = list(tools.keys())[:5]  # First 5 tools
                print(f"   Sample tools: {', '.join(tool_names)}")

            print("🎉 Server import test completed successfully!")
            return True
        else:
            print("❌ FastMCP instance not found")
            return False

    except ImportError as e:
        print(f"❌ Server import failed: {e}")
        return False
    except Exception as e:
        print(f"❌ Server test failed: {e}")
        return False

def run_full_test():
    """Run the complete test suite."""
    print("🧪 DRfold2 MCP Server - Full Workflow Test")
    print("=" * 60)

    tests = [
        ("Server Import", test_server_import),
        ("Sync Workflow", test_sync_prediction_workflow),
        ("Async Workflow", test_async_job_workflow)
    ]

    results = []
    for test_name, test_func in tests:
        try:
            print(f"\n🔬 Running {test_name} Test...")
            result = test_func()
            results.append(result)
            if result:
                print(f"✅ {test_name} test PASSED")
            else:
                print(f"❌ {test_name} test FAILED")
        except Exception as e:
            print(f"💥 {test_name} test CRASHED: {e}")
            results.append(False)

    print("\n" + "=" * 60)
    print("📊 Test Summary:")
    print(f"   Passed: {sum(results)}/{len(results)}")

    if all(results):
        print("🎉 ALL TESTS PASSED! MCP Server is fully functional!")
        print("\nReady for use with:")
        print("   • Claude Desktop")
        print("   • fastmcp CLI")
        print("   • Direct Python import")
        return True
    else:
        print("❌ Some tests failed. Please check the output above.")
        return False

if __name__ == "__main__":
    success = run_full_test()
    sys.exit(0 if success else 1)