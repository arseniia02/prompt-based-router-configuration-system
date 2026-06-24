from dataclasses import dataclass
from typing import Iterable
import time
import re
import shlex
import paramiko
from paramiko.ssh_exception import AuthenticationException


@dataclass
class SSHResult:
    success: bool
    outputs: dict[str, str]
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.success

    @property
    def message(self) -> str:
        return "SSH command execution completed." if self.success else (self.error or "SSH command execution failed.")


def run_show_commands(hostname: str, port: int, username: str, password: str, commands: Iterable[str]) -> SSHResult:
    if not password:
        return SSHResult(success=False, outputs={}, error="SSH password is missing. Check the router credential reference in backend .env.")
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    outputs: dict[str, str] = {}
    try:
        client.connect(hostname=hostname, port=port, username=username, password=password, timeout=12)
        for command in commands:
            outputs[command] = _run_vyos_show_command(client, command)
        combined = "\n".join(outputs.values()).lower()
        if "invalid command" in combined:
            return SSHResult(success=False, outputs=outputs, error="VyOS show command failed. Review command output.")
        return SSHResult(success=True, outputs=outputs)
    except AuthenticationException:
        return SSHResult(success=False, outputs=outputs, error="SSH authentication failed. Check the VyOS username and password stored outside the database.")
    except Exception as exc:
        return SSHResult(success=False, outputs=outputs, error=str(exc))
    finally:
        client.close()


def _run_vyos_show_command(client, command: str) -> str:
    candidates = [
        f"vbash -ic {shlex.quote(command)}",
        command,
    ]
    fallback_output = ""
    for remote_command in candidates:
        stdin, stdout, stderr = client.exec_command(remote_command, timeout=25, get_pty=False)
        stdout_text = stdout.read().decode("utf-8", errors="replace")
        stderr_text = stderr.read().decode("utf-8", errors="replace")
        output = _clean_terminal_output(stdout_text if stdout_text.strip() else stderr_text)
        fallback_output = output or fallback_output
        if output and not _looks_like_log_prompt_artifact(output):
            return output
    return fallback_output


def _looks_like_log_prompt_artifact(output: str) -> bool:
    normalized = (output or "").lower()
    artifact_markers = [
        "log file:",
        "overwrite, append",
        "don't log, or quit",
    ]
    return any(marker in normalized for marker in artifact_markers)


def run_configuration_commands(hostname: str, port: int, username: str, password: str, commands: Iterable[str]) -> SSHResult:
    if not password:
        return SSHResult(success=False, outputs={}, error="SSH password is missing. Check the router credential reference in backend .env.")
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    outputs: dict[str, str] = {}
    transcript: list[str] = []
    try:
        client.connect(hostname=hostname, port=port, username=username, password=password, timeout=12)
        shell = client.invoke_shell()
        time.sleep(0.5)
        _drain_shell(shell)

        for command in commands:
            shell.send(command + "\n")
            output = _clean_terminal_output(_read_shell_until_idle(shell))
            outputs[command] = output
            transcript.append(output)

        outputs["__full_session__"] = "\n\n".join(part for part in transcript if part)

        combined = "\n".join(outputs.values()).lower()
        failed_markers = [
            "commit failed",
            "invalid command",
            "syntax error",
            "set failed",
            "delete failed",
        ]
        matched_marker = next((marker for marker in failed_markers if marker in combined), None)
        if matched_marker:
            return SSHResult(success=False, outputs=outputs, error=f"VyOS configuration command failed after matching marker '{matched_marker}'. Review deployment command output.")
        return SSHResult(success=True, outputs=outputs)
    except AuthenticationException:
        return SSHResult(success=False, outputs=outputs, error="SSH authentication failed. Check the VyOS username and password stored outside the database.")
    except Exception as exc:
        return SSHResult(success=False, outputs=outputs, error=str(exc))
    finally:
        client.close()


def _drain_shell(shell) -> str:
    output_parts: list[str] = []
    while shell.recv_ready():
        output_parts.append(shell.recv(65535).decode("utf-8", errors="replace"))
        time.sleep(0.1)
    return "".join(output_parts)


def _read_shell_until_idle(shell, timeout: float = 25.0, idle_time: float = 1.5) -> str:
    output_parts: list[str] = []
    deadline = time.time() + timeout
    last_data_at = time.time()
    while time.time() < deadline:
        if shell.recv_ready():
            output_parts.append(shell.recv(65535).decode("utf-8", errors="replace"))
            last_data_at = time.time()
        elif time.time() - last_data_at >= idle_time:
            break
        time.sleep(0.1)
    return "".join(output_parts).strip()


def _clean_terminal_output(output: str) -> str:
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output or "")
    output = output.replace("\x1b=", "").replace("\x1b>", "")
    output = output.replace("\b", "")
    return output.strip()
