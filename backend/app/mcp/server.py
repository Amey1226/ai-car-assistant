"""MCP server — exposes the car assistant's 7 tools via Model Context Protocol.

The same tool registry used by the agentic pipeline is reused here so there
is a single source of truth for every vehicle action.

Connect from Claude Desktop by adding to claude_desktop_config.json:
{
  "mcpServers": {
    "car-assistant": {
      "url": "http://localhost:8000/mcp/sse"
    }
  }
}

SSE endpoints (relative to the /mcp mount point):
  GET  /mcp/sse        — open SSE stream
  POST /mcp/messages/  — post client messages
"""
import json

from mcp.server.fastmcp import FastMCP

from app.config import settings
from app.tools.registry import execute_tool

mcp = FastMCP("AI Car Assistant")

_USER_ID = settings.default_user_id


def _run(tool: str, args: dict) -> str:
    """Execute a registry tool and return its message as a string."""
    result = execute_tool(tool, args, _USER_ID)
    return result.get("message") or json.dumps(result)


# ------------------------------------------------------------------ tools

@mcp.tool()
def climate_control(
    action: str,
    temperature: int | None = None,
    fan_speed: int | None = None,
) -> str:
    """Control the car's AC and cabin climate.

    action      : on | off | set_temperature | set_fan_speed
    temperature : target °C (16-30), required for set_temperature
    fan_speed   : 0-5, required for set_fan_speed
    """
    args: dict = {"action": action}
    if temperature is not None:
        args["temperature"] = temperature
    if fan_speed is not None:
        args["fan_speed"] = fan_speed
    return _run("climate_control", args)


@mcp.tool()
def window_control(action: str, position: str = "all") -> str:
    """Open or close the car windows.

    action   : open | close
    position : driver | passenger | rear_left | rear_right | all
    """
    return _run("window_control", {"action": action, "position": position})


@mcp.tool()
def sunroof_control(action: str) -> str:
    """Open, close or tilt the sunroof.

    action : open | close | tilt
    """
    return _run("sunroof_control", {"action": action})


@mcp.tool()
def music_control(
    action: str,
    genre: str | None = None,
    track: str | None = None,
) -> str:
    """Control the in-car music player.

    action : play | pause | next | previous
    genre  : jazz | rock | pop | classical | lofi  (optional, for play)
    track  : specific track name  (optional)
    """
    args: dict = {"action": action}
    if genre:
        args["genre"] = genre
    if track:
        args["track"] = track
    return _run("music_control", args)


@mcp.tool()
def navigation(
    action: str,
    destination: str | None = None,
    category: str | None = None,
) -> str:
    """Set a navigation route or search for nearby places via Google Places.

    action      : route | nearby
    destination : place name or address  (required for route)
    category    : gas station | charging station | restaurant | coffee |
                  hospital | parking  (required for nearby)
    """
    args: dict = {"action": action}
    if destination:
        args["destination"] = destination
    if category:
        args["category"] = category
    return _run("navigation", args)


@mcp.tool()
def vehicle_status(metric: str = "all") -> str:
    """Report live vehicle sensor readings.

    metric : all | fuel | battery | tires | engine
    """
    return _run("vehicle_status", {"metric": metric})


@mcp.tool()
def emergency(action: str = "assistance") -> str:
    """Trigger emergency assistance or list emergency contacts.

    action : assistance | contacts
    """
    return _run("emergency", {"action": action})
