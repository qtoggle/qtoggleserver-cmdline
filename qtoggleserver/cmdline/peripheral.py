import asyncio
import logging
import re

from typing import Any

from qtoggleserver.core import ports as core_ports
from qtoggleserver.core.typing import NullablePortValue, PortValue
from qtoggleserver.lib import polled

from .. import cmdline
from .exceptions import CommandTimeout


PORT_PROPERTIES = {
    "id": {"type": "string", "display_name": "Port ID", "pattern": core_ports.ID_PATTERN, "required": True},
    "type": {
        "type": "string",
        "display_name": "Type",
        "choices": [
            {"value": core_ports.TYPE_BOOLEAN, "display_name": "Boolean"},
            {"value": core_ports.TYPE_NUMBER, "display_name": "Number"},
        ],
        "required": True,
    },
}


class CommandLine(polled.PolledPeripheral):
    DISPLAY_NAME = "Command Line"
    DESCRIPTION = "Reads and writes ports by running system commands."

    DEFAULT_POLL_INTERVAL = 10
    DEFAULT_RETRY_POLL_INTERVAL = 5
    DEFAULT_TIMEOUT = 5
    POLL_AFTER_WRITE = True

    PARAMS = {
        "read_command": {
            "display_name": "Read Command",
            "description": "The command that gives the values. Without it, ports only show what was written to them.",
            "group": "Commands",
            "order": 10,
        },
        "output_regexp": {
            "display_name": "Output Pattern",
            "description": (
                "A regular expression for the output of the read command. Its groups give the values of the ports, in "
                "order. Without a pattern, the exit code gives the values."
            ),
            "group": "Commands",
            "order": 20,
        },
        "write_command": {
            "display_name": "Write Command",
            "description": (
                "The command that writes the values. It gets them in environment variables named after the ports. "
                "Without it, ports are read-only."
            ),
            "group": "Commands",
            "order": 30,
        },
        "timeout": {
            "display_name": "Timeout",
            "description": "How long a command may take.",
            "unit": "seconds",
            "min": 1,
            "group": "Commands",
            "order": 40,
        },
        "ports": {
            "type": "list",
            "display_name": "Ports",
            "group": "Ports",
            "order": 200,
            "items": {"type": "object", "properties": PORT_PROPERTIES},
        },
        "port": {
            "type": "object",
            "display_name": "Single Port",
            "description": "A shorter way to define only one port. It is not used if there is a list of ports.",
            "group": "Ports",
            "order": 210,
            "properties": PORT_PROPERTIES,
        },
    }

    logger = logging.getLogger(cmdline.__name__)

    def __init__(
        self,
        *,
        output_regexp: str | None = None,
        read_command: str | None = None,
        write_command: str | None = None,
        ports: list[dict[str, Any]] | None = None,
        port: dict[str, Any] | None = None,
        timeout: int = DEFAULT_TIMEOUT,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)

        self._output_regexp: re.Pattern | None = None
        self._read_command: str | None = read_command
        self._write_command: str | None = write_command
        self._port_details: list[dict[str, Any]] = ports
        self._timeout: int = timeout

        if port and not ports:
            self._port_details = [port]

        if output_regexp:
            self._output_regexp = re.compile(output_regexp, re.MULTILINE | re.DOTALL)

        self._values: dict[str, float | None] = {p["id"]: None for p in self._port_details}

    async def run_command(self, cmd: str, env: dict[str, str] | None) -> tuple[str, int]:
        self.debug('executing command "%s"', cmd)

        p = await asyncio.create_subprocess_shell(
            cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env
        )

        try:
            stdout, stderr = await asyncio.wait_for(p.communicate(), timeout=self._timeout)
        except TimeoutError:
            raise CommandTimeout()

        if stderr:
            stderr = stderr.decode().strip()
            stderr = stderr.replace("\n", "\\n")
            self.warning("command returned stderr: %s", stderr)

        stdout = stdout.decode().strip()

        return stdout, p.returncode

    async def poll(self) -> None:
        if not self._read_command:
            return

        output, exit_code = await self.run_command(self._read_command, env=None)

        if self._output_regexp:
            m = self._output_regexp.match(output)
            if not m:
                # If output doesn't match our regexp, use None for all values
                for k in self._values:
                    self._values[k] = None

                return

            groups = list(m.groups())
            if not groups:
                groups = [output] * len(self._port_details)

            while len(groups) < len(self._port_details):
                groups.append("")

            for i, p in enumerate(self._port_details):
                g = groups[i].strip().lower()
                try:
                    value = int(g)
                except ValueError:
                    try:
                        value = float(g)
                    except ValueError:
                        value = None

                if (p["type"] == core_ports.TYPE_BOOLEAN) and (value is None):
                    value = int(g == "true")  # for boolean ports, text "true" is also accepted

                self._values[p["id"]] = value
        else:
            # When no regexp is given, use exit code
            for i, k in enumerate(self._values):
                if self._port_details[i]["type"] == core_ports.TYPE_BOOLEAN:
                    self._values[k] = int(not exit_code)  # process exit code 0 means true
                else:
                    self._values[k] = exit_code

    def get_value(self, port_id: str) -> NullablePortValue:
        return self._values.get(port_id)

    def update_value(self, port_id: str, value: PortValue) -> None:
        if isinstance(value, bool):
            value = int(value)  # keep only int/float values

        self._values[port_id] = value

    async def write_values(self) -> None:
        env = {}
        for port_id, value in self._values.items():
            if value is None:
                value = ""
            else:
                value = str(value)

            port_id = re.sub("[^a-zA-Z0-9_-]", "_", port_id)
            env[port_id] = value

        _, exit_code = await self.run_command(self._write_command, env=env)

        if exit_code:
            self.warning("command returned non-zero exit code %d", exit_code)

    async def make_port_args(self) -> list[dict[str, Any]]:
        from .ports import CommandLinePort

        return [
            {"driver": CommandLinePort, "id": p["id"], "type": p["type"], "writable": self._write_command is not None}
            for p in self._port_details
        ]
