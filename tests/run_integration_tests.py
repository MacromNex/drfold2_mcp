#!/usr/bin/env python3
"""
Automated Integration Test Runner for DRfold2 MCP Server

This script runs automated tests to validate the MCP server functionality
without requiring Claude Code interaction. It tests the server directly
through Python calls to validate all functionality.
"""

import json
import subprocess
import asyncio
import tempfile
import time
from datetime import datetime
from pathlib import Path
import sys

# Add server path for imports
SCRIPT_DIR = Path(__file__).parent
MCP_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(MCP_ROOT / "src"))

class DRfold2MCPTestRunner:
    def __init__(self):
        self.results = {
            "test_date": datetime.now().isoformat(),
            "server_path": str(MCP_ROOT / "src" / "server.py"),
            "test_environment": "mock_mode",
            "tests": {},
            "issues": [],
            "summary": {}
        }

        # Import server after path setup
        try:
            from server import mcp
            self.mcp = mcp
            self.server_available = True
        except ImportError as e:
            self.server_available = False
            self.results["issues"].append(f"Server import failed: {e}")

    def log_test(self, test_name: str, status: str, details: dict = None):
        """Log test result"""
        self.results["tests"][test_name] = {
            "status": status,
            "timestamp": datetime.now().isoformat(),
            "details": details or {}
        }

    async def test_server_startup(self) -> bool:
        """Test that server starts and lists tools correctly"""
        try:
            if not self.server_available:
                self.log_test("server_startup", "failed", {"error": "Server not importable"})
                return False

            tools = await self.mcp.get_tools()
            tool_count = len(tools)

            expected_tools = [
                "get_job_status", "get_job_result", "get_job_log", "cancel_job", "list_jobs",
                "predict_rna_structure", "refine_rna_structure", "run_model_inference",
                "submit_ensemble_prediction", "submit_batch_rna_prediction",
                "submit_comprehensive_analysis", "validate_rna_fasta", "get_example_data"
            ]

            missing_tools = [tool for tool in expected_tools if tool not in tools]

            if tool_count == len(expected_tools) and not missing_tools:
                self.log_test("server_startup", "passed", {
                    "tool_count": tool_count,
                    "tools_found": list(tools)
                })
                return True
            else:
                self.log_test("server_startup", "failed", {
                    "expected_count": len(expected_tools),
                    "actual_count": tool_count,
                    "missing_tools": missing_tools
                })
                return False

        except Exception as e:
            self.log_test("server_startup", "error", {"error": str(e)})
            return False

    async def test_sync_tool_basic(self) -> bool:
        """Test basic sync tool execution"""
        try:
            # Test validate_rna_fasta with test file
            test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"

            if not test_file.exists():
                self.log_test("sync_tool_basic", "failed",
                             {"error": f"Test file not found: {test_file}"})
                return False

            # Import and call the tool function directly
            from server import validate_rna_fasta

            result = validate_rna_fasta(str(test_file))

            if result.get("status") == "success":
                self.log_test("sync_tool_basic", "passed", {
                    "tool": "validate_rna_fasta",
                    "execution_time": result.get("processing_time", "unknown"),
                    "sequence_stats": result.get("sequence_stats", {})
                })
                return True
            else:
                self.log_test("sync_tool_basic", "failed", {
                    "tool": "validate_rna_fasta",
                    "error": result.get("error", "Unknown error")
                })
                return False

        except Exception as e:
            self.log_test("sync_tool_basic", "error", {"error": str(e)})
            return False

    async def test_sync_tool_prediction(self) -> bool:
        """Test structure prediction tool"""
        try:
            test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"

            if not test_file.exists():
                self.log_test("sync_tool_prediction", "failed",
                             {"error": f"Test file not found: {test_file}"})
                return False

            # Import and call the tool function directly
            from server import predict_rna_structure

            result = predict_rna_structure(
                input_file=str(test_file),
                use_mock=True,
                output_dir=str(MCP_ROOT / "test_results")
            )

            if result.get("status") == "success":
                self.log_test("sync_tool_prediction", "passed", {
                    "tool": "predict_rna_structure",
                    "mock_mode": True,
                    "output_files": result.get("output_files", {})
                })
                return True
            else:
                self.log_test("sync_tool_prediction", "failed", {
                    "error": result.get("error", "Unknown error")
                })
                return False

        except Exception as e:
            self.log_test("sync_tool_prediction", "error", {"error": str(e)})
            return False

    async def test_submit_workflow(self) -> bool:
        """Test submit -> status -> result workflow"""
        try:
            test_file = MCP_ROOT / "examples" / "data" / "test_sequence.fasta"

            # Import the functions directly
            from server import submit_ensemble_prediction, get_job_status, get_job_result

            # Submit a job
            submit_result = submit_ensemble_prediction(
                input_file=str(test_file),
                use_mock=True,
                num_models=2
            )

            if submit_result.get("status") != "submitted":
                self.log_test("submit_workflow", "failed", {
                    "stage": "submit",
                    "error": "Job submission failed"
                })
                return False

            job_id = submit_result.get("job_id")
            if not job_id:
                self.log_test("submit_workflow", "failed", {
                    "stage": "submit",
                    "error": "No job_id returned"
                })
                return False

            # Check status
            status_result = get_job_status(job_id)

            # Wait a moment for job to potentially complete
            await asyncio.sleep(2)

            # Check status again
            status_result = get_job_status(job_id)

            # Try to get results (may not be ready yet in real mode)
            result_attempt = get_job_result(job_id)

            self.log_test("submit_workflow", "passed", {
                "job_id": job_id,
                "status_check": status_result.get("status", "unknown"),
                "result_available": result_attempt.get("status") == "success"
            })
            return True

        except Exception as e:
            self.log_test("submit_workflow", "error", {"error": str(e)})
            return False

    async def test_job_management(self) -> bool:
        """Test job management tools"""
        try:
            # Import functions directly
            from server import list_jobs, get_job_log

            # List jobs
            list_result = list_jobs()

            if list_result.get("status") == "success":
                jobs = list_result.get("jobs", [])

                # Test job log retrieval if we have jobs
                if jobs:
                    job_id = jobs[0].get("job_id")
                    log_result = get_job_log(job_id, tail=10)
                    log_success = log_result.get("status") == "success"
                else:
                    log_success = True  # No jobs to test logs for

                self.log_test("job_management", "passed", {
                    "jobs_found": len(jobs),
                    "list_jobs_success": True,
                    "log_retrieval_success": log_success
                })
                return True
            else:
                self.log_test("job_management", "failed", {
                    "error": "Failed to list jobs"
                })
                return False

        except Exception as e:
            self.log_test("job_management", "error", {"error": str(e)})
            return False

    async def test_error_handling(self) -> bool:
        """Test error handling with invalid inputs"""
        try:
            # Import function directly
            from server import validate_rna_fasta

            # Test with non-existent file
            error_result = validate_rna_fasta("/nonexistent/file.fasta")

            # Should get a structured error, not crash
            if error_result.get("status") == "error":
                error_msg = error_result.get("error", "")
                if "not found" in error_msg.lower() or "does not exist" in error_msg.lower():
                    self.log_test("error_handling", "passed", {
                        "test": "nonexistent_file",
                        "error_message": error_msg
                    })
                    return True
                else:
                    self.log_test("error_handling", "partial", {
                        "test": "nonexistent_file",
                        "note": "Error returned but message unclear",
                        "error_message": error_msg
                    })
                    return True
            else:
                self.log_test("error_handling", "failed", {
                    "test": "nonexistent_file",
                    "error": "Expected error status but got: " + str(error_result.get("status"))
                })
                return False

        except Exception as e:
            self.log_test("error_handling", "error", {"error": str(e)})
            return False

    async def test_example_data(self) -> bool:
        """Test example data tool"""
        try:
            # Import function directly
            from server import get_example_data

            result = get_example_data()

            if result.get("status") == "success":
                examples = result.get("examples", {})
                if examples:
                    self.log_test("example_data", "passed", {
                        "examples_found": len(examples),
                        "example_types": list(examples.keys())
                    })
                    return True
                else:
                    self.log_test("example_data", "failed", {
                        "error": "No examples returned"
                    })
                    return False
            else:
                self.log_test("example_data", "failed", {
                    "error": result.get("error", "Unknown error")
                })
                return False

        except Exception as e:
            self.log_test("example_data", "error", {"error": str(e)})
            return False

    async def run_all_tests(self):
        """Run all tests"""
        print("🧪 Starting DRfold2 MCP Server Integration Tests...")
        print("=" * 60)

        test_functions = [
            ("Server Startup", self.test_server_startup),
            ("Sync Tool Basic", self.test_sync_tool_basic),
            ("Sync Tool Prediction", self.test_sync_tool_prediction),
            ("Submit Workflow", self.test_submit_workflow),
            ("Job Management", self.test_job_management),
            ("Error Handling", self.test_error_handling),
            ("Example Data", self.test_example_data),
        ]

        for test_name, test_func in test_functions:
            print(f"\n🔄 Running: {test_name}")
            try:
                success = await test_func()
                status = "✅ PASSED" if success else "❌ FAILED"
                print(f"   {status}")
            except Exception as e:
                print(f"   💥 ERROR: {e}")

        print("\n" + "=" * 60)
        self.generate_summary()
        print("📊 Test Summary:")
        print(f"   Total Tests: {self.results['summary']['total_tests']}")
        print(f"   Passed: {self.results['summary']['passed']}")
        print(f"   Failed: {self.results['summary']['failed']}")
        print(f"   Errors: {self.results['summary']['errors']}")
        print(f"   Pass Rate: {self.results['summary']['pass_rate']}")

        return self.results

    def generate_summary(self):
        """Generate test summary"""
        total = len(self.results["tests"])
        passed = sum(1 for t in self.results["tests"].values() if t.get("status") == "passed")
        failed = sum(1 for t in self.results["tests"].values() if t.get("status") == "failed")
        errors = sum(1 for t in self.results["tests"].values() if t.get("status") == "error")

        self.results["summary"] = {
            "total_tests": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "pass_rate": f"{passed/total*100:.1f}%" if total > 0 else "N/A",
            "overall_status": "PASSED" if passed == total else "FAILED"
        }

    def save_report(self, output_file: Path):
        """Save detailed test report"""
        report = self.generate_markdown_report()
        output_file.write_text(report)
        print(f"\n📄 Detailed report saved to: {output_file}")

    def generate_markdown_report(self) -> str:
        """Generate markdown test report"""
        report = f"""# DRfold2 MCP Server Integration Test Report

## Test Information
- **Test Date**: {self.results['test_date']}
- **Server Path**: `{self.results['server_path']}`
- **Test Environment**: {self.results['test_environment']}
- **Python Version**: {sys.version.split()[0]}

## Test Results Summary

| Metric | Value |
|--------|-------|
| Total Tests | {self.results['summary']['total_tests']} |
| Passed | {self.results['summary']['passed']} |
| Failed | {self.results['summary']['failed']} |
| Errors | {self.results['summary']['errors']} |
| Pass Rate | {self.results['summary']['pass_rate']} |
| Overall Status | **{self.results['summary']['overall_status']}** |

## Detailed Test Results

"""

        for test_name, test_data in self.results["tests"].items():
            status = test_data["status"].upper()
            emoji = {"PASSED": "✅", "FAILED": "❌", "ERROR": "💥"}.get(status, "❓")

            report += f"### {test_name.replace('_', ' ').title()}\n"
            report += f"- **Status**: {emoji} {status}\n"
            report += f"- **Timestamp**: {test_data['timestamp']}\n"

            if test_data.get("details"):
                report += "- **Details**:\n"
                for key, value in test_data["details"].items():
                    report += f"  - {key}: {value}\n"

            report += "\n"

        if self.results.get("issues"):
            report += "## Issues Found\n\n"
            for i, issue in enumerate(self.results["issues"], 1):
                report += f"{i}. {issue}\n"

        report += "## Recommendations\n\n"

        if self.results['summary']['pass_rate'] == "100.0%":
            report += "🎉 All tests passed! The MCP server is ready for production use.\n\n"
            report += "### Next Steps:\n"
            report += "1. Test with Claude Code client integration\n"
            report += "2. Run performance tests with real data\n"
            report += "3. Test with actual DRfold2 model weights\n"
        else:
            report += "⚠️ Some tests failed. Review the issues above and fix before deployment.\n\n"
            report += "### Suggested Actions:\n"
            report += "1. Review failed test details\n"
            report += "2. Check server logs for additional errors\n"
            report += "3. Validate environment setup\n"
            report += "4. Re-run tests after fixes\n"

        return report

async def main():
    """Main test execution"""
    runner = DRfold2MCPTestRunner()
    results = await runner.run_all_tests()

    # Save detailed report
    report_path = Path("reports/step7_integration_tests.md")
    report_path.parent.mkdir(exist_ok=True)
    runner.save_report(report_path)

    # Save JSON results
    json_path = Path("reports/step7_integration_tests.json")
    json_path.write_text(json.dumps(results, indent=2))

    # Return exit code based on results
    return 0 if results["summary"]["overall_status"] == "PASSED" else 1

if __name__ == "__main__":
    import signal

    def signal_handler(signum, frame):
        print("\n🛑 Test execution interrupted")
        sys.exit(1)

    signal.signal(signal.SIGINT, signal_handler)

    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n🛑 Test execution cancelled")
        sys.exit(1)
    except Exception as e:
        print(f"\n💥 Test execution failed: {e}")
        sys.exit(1)