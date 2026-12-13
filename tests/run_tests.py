#!/usr/bin/env python3
"""
Test runner script for Garmin Running Analysis.

This script provides a convenient way to run tests with different options.
Usage:
    python tests/run_tests.py              # Run all tests
    python tests/run_tests.py -v           # Run all tests with verbose output
    python tests/run_tests.py --cov        # Run tests with coverage
    python tests/run_tests.py --focus garmin  # Run only garmin-related tests
    python tests/run_tests.py --help       # Show help
"""

import argparse
import subprocess
import sys
import os


def run_tests(test_path="tests/", verbose=False, with_coverage=False, focus=None):
    """Run pytest with the specified options."""
    
    # Build the pytest command
    cmd = [sys.executable, "-m", "pytest"]
    
    # Add verbosity
    if verbose:
        cmd.append("-v")
    
    # Add coverage if requested
    if with_coverage:
        cmd.extend(["--cov=src", "--cov-report=term"])
    
    # Add test path
    cmd.append(test_path)
    
    # Add focus filter if specified
    if focus:
        cmd.extend(["-k", focus])
    
    # Print the command being run
    print(f"Running: {' '.join(cmd)}")
    print("-" * 50)
    
    # Run the command
    try:
        result = subprocess.run(cmd, check=False, capture_output=False)
        return result.returncode
    except Exception as e:
        print(f"Error running tests: {e}")
        return 1


def main():
    """Main function to parse arguments and run tests."""
    parser = argparse.ArgumentParser(
        description="Run tests for Garmin Running Analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python tests/run_tests.py                    # Run all tests
  python tests/run_tests.py -v                 # Run with verbose output
  python tests/run_tests.py --cov             # Run with coverage
  python tests/run_tests.py --focus garmin    # Run only garmin tests
  python tests/run_tests.py -v --cov          # Run with verbose + coverage
        """
    )
    
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show verbose test output"
    )
    
    parser.add_argument(
        "--cov",
        action="store_true",
        help="Run tests with coverage analysis"
    )
    
    parser.add_argument(
        "--focus",
        type=str,
        default=None,
        help="Focus on tests matching this pattern (e.g., 'garmin', 'sync', 'activity')"
    )
    
    parser.add_argument(
        "--test-path",
        type=str,
        default="tests/",
        help="Path to test directory or file (default: tests/)"
    )
    
    args = parser.parse_args()
    
    # Check if pytest is available
    try:
        import pytest
    except ImportError:
        print("❌ pytest is not installed. Installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pytest", "pytest-mock"], check=True)
    
    # Check if coverage is requested but not available
    if args.cov:
        try:
            import pytest_cov
        except ImportError:
            print("❌ pytest-cov is not installed. Installing...")
            subprocess.run([sys.executable, "-m", "pip", "install", "pytest-cov"], check=True)
    
    # Run the tests
    print("🧪 Running Garmin Running Analysis Tests")
    print("=" * 50)
    
    exit_code = run_tests(
        test_path=args.test_path,
        verbose=args.verbose,
        with_coverage=args.cov,
        focus=args.focus
    )
    
    # Print summary
    print("=" * 50)
    if exit_code == 0:
        print("✅ All tests passed!")
    else:
        print(f"❌ Tests failed with exit code {exit_code}")
    
    return exit_code


if __name__ == "__main__":
    sys.exit(main())