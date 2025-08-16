import asyncio
import logging
import os
import shlex
import sys
import time
from typing import IO, Any, Dict, List, Optional, Union

if sys.platform != "win32":
    import pwd


from mcp_shell_server.command_preprocessor import CommandPreProcessor
from mcp_shell_server.command_validator import CommandValidator
from mcp_shell_server.directory_manager import DirectoryManager
from mcp_shell_server.process_manager import ProcessManager


class ShellExecutor:
    """Executes shell commands with validation and process management."""

    def __init__(self, allow_commands: Optional[List[str]] = None):
        self.allow_commands = allow_commands or []
        self.validator = CommandValidator(self.allow_commands)
        self.dir_manager = DirectoryManager()
        self.proc_manager = ProcessManager()
        self.preprocessor = CommandPreProcessor()

    def _get_default_shell(self) -> str:
        """Get the login shell of the current user."""
        if sys.platform == "win32":
            return os.environ.get("COMSPEC", "cmd.exe")
        try:
            return pwd.getpwuid(os.getuid()).pw_shell
        except (AttributeError, ImportError, KeyError):
            # Fallback for non-Windows systems where pwd might fail
            return os.environ.get("SHELL", "/bin/sh")

    async def execute(
        self,
        command: List[str],
        directory: str,
        stdin: Optional[str] = None,
        timeout: Optional[int] = None,
        envs: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Executes a command and returns the result."""
        start_time = time.time()
        process = None

        try:
            self.dir_manager.validate(directory)
            cleaned_command = self.preprocessor.preprocess(command)
            self.validator.validate(cleaned_command)

            cmd_string = " ".join(map(shlex.quote, cleaned_command))
            
            process, _, _, _ = await self.proc_manager.create(
                cmd_string,
                cwd=directory,
                env=envs,
            )

            stdout, stderr = await self.proc_manager.communicate(
                process, stdin, timeout
            )

            return {
                "status": process.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "execution_time": time.time() - start_time,
            }

        except (ValueError, PermissionError) as e:
            logging.warning(f"Execution error: {e}")
            return {
                "error": str(e),
                "status": 1,
                "stdout": "",
                "stderr": str(e),
                "execution_time": time.time() - start_time,
            }
        except asyncio.TimeoutError:
            logging.warning(f"Command timed out after {timeout} seconds")
            return {
                "error": f"Command timed out after {timeout} seconds",
                "status": -1,
                "stdout": "",
                "stderr": "Timeout",
                "execution_time": time.time() - start_time,
            }
        except Exception as e:
            logging.error(f"An unexpected error occurred: {e}", exc_info=True)
            return {
                "error": f"An unexpected error occurred: {e}",
                "status": -1,
                "stdout": "",
                "stderr": str(e),
                "execution_time": time.time() - start_time,
            }
        finally:
            if process:
                await self.proc_manager.cleanup(process)
