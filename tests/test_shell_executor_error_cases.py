import asyncio
import os
import tempfile
from unittest.mock import MagicMock

import pytest
from mcp_shell_server.process_manager import ProcessManager
from mcp_shell_server.shell_executor import ShellExecutor


def clear_env(monkeypatch):
    monkeypatch.delenv("ALLOW_COMMANDS", raising=False)
    monkeypatch.delenv("ALLOWED_COMMANDS", raising=False)


@pytest.fixture
def shell_executor():
    """Fixture to create a ShellExecutor."""
    return ShellExecutor(allow_commands=["ls", "echo", "cat", "sleep"])


@pytest.fixture
def temp_test_dir():
    """Fixture to create a temporary test directory."""
    with tempfile.TemporaryDirectory() as tmpdirname:
        yield tmpdirname


@pytest.mark.asyncio
async def test_empty_command_validation():
    """Test validation of empty commands"""
    executor = ShellExecutor()

    # Test empty command
    with pytest.raises(ValueError, match="Empty command"):
        executor._validate_command([])


@pytest.mark.asyncio
async def test_no_allowed_commands_validation(monkeypatch):
    """Test validation when no commands are allowed"""
    # Remove ALLOW_COMMANDS
    monkeypatch.delenv("ALLOW_COMMANDS", raising=False)
    monkeypatch.delenv("ALLOWED_COMMANDS", raising=False)

    executor = ShellExecutor()
    with pytest.raises(
        ValueError,
        match="No commands are allowed. Please set ALLOW_COMMANDS environment variable.",
    ):
        executor.validator.validate_command(["any_command"])


@pytest.mark.asyncio
async def test_shell_operator_validation():
    """Test validation of shell operators"""
    executor = ShellExecutor()

    operators = [";", "&&", "||", "|"]
    for op in operators:
        # Test shell operator validation
        with pytest.raises(ValueError, match=f"Unexpected shell operator: {op}"):
            executor._validate_no_shell_operators(op)


@pytest.mark.asyncio
async def test_process_execution_timeout(monkeypatch, temp_test_dir):
    """Test process execution timeout handling"""
    monkeypatch.setenv("ALLOW_COMMANDS", "sleep")
    executor = ShellExecutor()

    # Test process timeout
    command = ["sleep", "5"]
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(executor.execute(command, temp_test_dir), timeout=0.1)


@pytest.mark.asyncio
async def test_process_failure(monkeypatch, temp_test_dir):
    """Test handling of process execution failure"""
    monkeypatch.setenv("ALLOW_COMMANDS", "false")
    executor = ShellExecutor()

    # false command always returns exit code 1
    result = await executor.execute(["false"], temp_test_dir)
    assert result["status"] == 1


@pytest.mark.asyncio
async def test_directory_validation():
    """Test directory validation"""
    executor = ShellExecutor()

    # Test missing directory
    with pytest.raises(ValueError, match="Directory is required"):
        executor._validate_directory(None)

    # Test relative path
    with pytest.raises(ValueError, match="Directory must be an absolute path"):
        executor._validate_directory("relative/path")

    # Test non-existent directory
    with pytest.raises(ValueError, match="Directory does not exist"):
        executor._validate_directory("/nonexistent/directory")


@pytest.mark.asyncio
async def test_execute_nonexistent_command(shell_executor, temp_test_dir):
    """Test executing a nonexistent command."""
    result = await shell_executor.execute(
        command=["nonexistentcommand12345"], directory=temp_test_dir
    )
    assert result["status"] != 0
    assert "not found" in result["stderr"].lower() or "not recognized" in result["stderr"].lower()


@pytest.mark.asyncio
async def test_execute_command_with_error(shell_executor, temp_test_dir):
    """Test executing a command that produces an error."""
    # 'cat' on a nonexistent file should produce an error
    result = await shell_executor.execute(
        command=["cat", "nonexistent-file-for-sure"], directory=temp_test_dir
    )
    assert result["status"] != 0
    assert "No such file or directory" in result["stderr"] or "cannot find the file" in result["stderr"]


@pytest.mark.asyncio
async def test_execute_in_nonexistent_directory(shell_executor):
    """Test executing a command in a nonexistent directory."""
    result = await shell_executor.execute(
        command=["ls"], directory="/nonexistent-directory-for-sure-123"
    )
    assert result["status"] == 1
    assert "Directory does not exist" in result["error"]


@pytest.mark.asyncio
async def test_execute_command_not_allowed(temp_test_dir):
    """Test executing a command that is not in the allow list."""
    # Create an executor with a very limited command list
    executor = ShellExecutor(allow_commands=["ls"])
    result = await executor.execute(command=["echo", "hello"], directory=temp_test_dir)
    assert result["status"] == 1
    assert "Command not allowed" in result["error"]


@pytest.mark.asyncio
async def test_execute_with_timeout(shell_executor, temp_test_dir):
    """Test command execution with a timeout."""
    # Use Python to ensure a cross-platform long-running command
    long_running_command = ["python", "-c", "import time; time.sleep(5)"]
    result = await shell_executor.execute(
        command=long_running_command, directory=temp_test_dir, timeout=1
    )
    assert result["status"] == -1
    assert "Command timed out" in result["error"]
