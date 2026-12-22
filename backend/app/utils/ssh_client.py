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
    local_ip: str | None = None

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
        return SSHResult(success=True, outputs=outputs, local_ip=client.get_transport().sock.getsockname()[0])
    except AuthenticationException:
        return SSHResult(success=False, outputs=outputs, error="SSH authentication failed. Check the VyOS username and password stored outside the database.")
    except Exception as exc:
        return SSHResult(success=False, outputs=outputs, error=str(exc))
    finally:
        client.close()


def _clean_show_stream(text: str) -> str:
    # Interactive vbash emits these when SSH runs without a controlling terminal.
    return "\n".join(
        line for line in _clean_terminal_output(text).splitlines()
        if line.strip() != "vbash: no job control in this shell"
        and not re.fullmatch(r"vbash: cannot set terminal process group \(-?\d+\): Inappropriate ioctl for device", line.strip())
    ).strip()


def _run_vyos_show_command(client, command: str) -> str:
    candidates = [
        f"vbash -ic {shlex.quote(command)}",
        command,
    ]
    for remote_command in candidates:
        stdin, stdout, stderr = client.exec_command(remote_command, timeout=25, get_pty=False)
        output = _clean_show_stream(stdout.read().decode("utf-8", errors="replace"))
        error = _clean_show_stream(stderr.read().decode("utf-8", errors="replace"))
        status = stdout.channel.recv_exit_status()
        # A filtered VyOS query returns 1 when no configuration lines match.
        if status == 1 and not output and not error and "| match " in command:
            return ""
        diagnostic = re.search(r"(?im)^\s*%?\s*(invalid command|permission denied|syntax error|command not found|error:).*", output)
        if status != 0 or error or diagnostic:
            reason = error or (diagnostic.group().strip() if diagnostic else "No diagnostic returned.")
            raise RuntimeError(f"VyOS show command failed (exit {status}): {reason[:200]}")
        if _looks_like_log_prompt_artifact(output):
            continue
        if output or "| match " in command:
            return output
    raise RuntimeError("VyOS show command returned no usable output.")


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
    phase = "SSH connection"
    try:
        client.connect(hostname=hostname, port=port, username=username, password=password, timeout=12)
        shell = client.invoke_shell()
        shell.settimeout(30)
        phase = "opening the operational shell"
        _wait_for_prompt(shell, "$", 20)
        committed = saved = False
        for index, command in enumerate(commands, 1):
            verb = command.strip().split()[0]
            phase = f"command {index} ({verb})"
            shell.sendall(command + "\n")
            output = _wait_for_prompt(shell, "$" if verb == "exit" else "#", 90 if verb in {"commit", "save"} else 30)
            outputs[command] = output
            transcript.append(output)
            # Ignore the echoed command; a description may itself contain an error word.
            body = "\n".join(line for line in output.splitlines() if line.strip() != command.strip())
            failure = re.search(
                r"(?im)^\s*(?:% ?)?(invalid command|syntax error|invalid value|configuration path:|"
                r"permission denied|access denied|commit failed|save failed|set failed|delete failed|"
                r"failed to |configuration failed|error:|command not found|configuration is locked)"
                r"|(?im:^\s*.*(?:is not valid|is not a valid|: command not found|commit error|configuration session is locked))",
                body,
            )
            if failure:
                if verb in {"set", "delete", "commit"}:
                    diagnostic = "\n".join(
                        line.rstrip() for line in body.splitlines()
                        if line.strip() != "[edit]" and not re.fullmatch(r"\S+@\S+[#\$]", line.strip())
                    ).strip()
                    return SSHResult(False, outputs, f"VyOS rejected {phase}:\n{diagnostic}")
                reason = (failure.group(1) or "configuration error").strip()
                return SSHResult(False, outputs, f"VyOS rejected {phase}: {reason}. Check the router before retrying.")
            if verb in {"set", "delete"}:
                committed = saved = False
            elif verb == "commit":
                committed = True
            elif verb == "save":
                saved = committed
        outputs["__full_session__"] = "\n\n".join(transcript)
        if not saved:
            return SSHResult(False, outputs, "The commit and save sequence was incomplete.")
        return SSHResult(True, outputs)
    except (TimeoutError, EOFError) as error:
        return SSHResult(False, outputs, f"Could not confirm {phase}: {error}. Check router state before retrying.")
    except AuthenticationException:
        return SSHResult(success=False, outputs=outputs, error="SSH authentication failed. Check the VyOS username and password stored outside the database.")
    except Exception as exc:
        return SSHResult(success=False, outputs=outputs, error=str(exc))
    finally:
        client.close()


def _wait_for_prompt(shell, expected: str, timeout: float) -> str:
    deadline = time.monotonic() + timeout
    buf = bytearray()
    while time.monotonic() < deadline:
        if shell.recv_ready():
            chunk = shell.recv(65535)
            if not chunk:
                raise EOFError("SSH channel closed")
            buf.extend(chunk)
            output = _clean_terminal_output(buf.decode("utf-8", errors="replace"))
            if re.search(r"(?m)^[^\s]+@[^\s]+[#$]\Z", output):
                if not output.endswith(expected):
                    raise EOFError("unexpected VyOS command mode")
                return output
        elif shell.closed:
            raise EOFError("SSH channel closed")
        else:
            time.sleep(0.05)
    raise TimeoutError("timed out waiting for the VyOS prompt")


def _clean_terminal_output(output: str) -> str:
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output or "")
    output = output.replace("\x1b=", "").replace("\x1b>", "")
    output = output.replace("\b", "")
    return output.strip()
