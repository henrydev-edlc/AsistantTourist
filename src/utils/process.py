"""Ejecución de comandos externos (ffmpeg, ffprobe, whisper, edge-tts, aws) sin bloquear."""

import asyncio
import logging
import os
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class CommandResult:
    return_code: int
    stdout: str
    stderr: str

    @property
    def is_success(self) -> bool:
        return self.return_code == 0


async def run_command(
    *args: str,
    extra_env: dict[str, str] | None = None,
    timeout_seconds: float = 300,
) -> CommandResult:
    """Corre un comando sin shell. Nunca loguea extra_env (puede llevar credenciales)."""
    env = {**os.environ, **(extra_env or {})}
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
    except FileNotFoundError:
        logger.error(f"No se encontró el comando {args[0]}")
        return CommandResult(127, "", f"{args[0]} no encontrado")

    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout_seconds)
    except TimeoutError:
        process.kill()
        await process.wait()
        logger.error(f"{args[0]} excedió {timeout_seconds}s")
        return CommandResult(124, "", f"{args[0]} excedió {timeout_seconds}s")

    return CommandResult(
        process.returncode or 0,
        stdout.decode(errors="replace"),
        stderr.decode(errors="replace"),
    )
