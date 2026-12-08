"""Throwaway MCP connectivity spike for the in-Capture Tcl bridge."""

import socket
import sys

from mcp.server.fastmcp import FastMCP


server = FastMCP("OrCAD Capture bridge experiment")


@server.tool()
def capture_status() -> dict:
    """Check the Tcl bridge and whether Capture exposes a database session."""
    with socket.create_connection(("127.0.0.1", 47821), timeout=5) as connection:
        connection.sendall(b"PING\n")
        with connection.makefile("rb") as response:
            line = response.readline(1025)
    if len(line) > 1024 or not line.endswith(b"\n"):
        raise ValueError("Invalid or incomplete bridge response")
    fields = line.decode("ascii").strip().split("|")
    if len(fields) != 3 or fields[0] != "OK" or fields[2] not in {"0", "1"}:
        raise ValueError("Unexpected bridge response")
    return {"tcl_version": fields[1], "capture_session_available": fields[2] == "1"}


if __name__ == "__main__":
    if "--probe" in sys.argv:
        print(capture_status())
    else:
        server.run(transport="stdio")
