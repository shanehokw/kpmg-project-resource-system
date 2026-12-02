"""Run the adapter over stdio: `python -m mcp_adapter`.

Standard output carries the MCP protocol, so messages go to standard error.
"""

import sys

from mcp_adapter.client import ApiClient, ConfigurationError, Settings
from mcp_adapter.server import build_server

EXIT_CONFIGURATION = 2


def main() -> None:
    try:
        settings = Settings.from_environment()
    except ConfigurationError as error:
        print(error, file=sys.stderr)
        sys.exit(EXIT_CONFIGURATION)
    build_server(ApiClient(settings)).run("stdio")


if __name__ == "__main__":
    main()
