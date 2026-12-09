"""Redis keys shared by the lab agent (host, next to the emulators) and the backend.

The backend mirrors these in `backend/app/services/lab_bridge.py`. Keep in sync.

Sessions own a device, and a device owns its stream, input queue and proxy
history, so per-device data is keyed by SLOT - the emulator's console port
(emulator-5554 -> 5554). The backend derives the same slot from the session's
serial, so no lookup is needed on either side.
"""

AGENT = "masdojo:lab:agent"  # agent heartbeat (json, short TTL)
AGGREGATE = "masdojo:lab:aggregate"  # set of slots someone is currently watching

CONSOLE_BASE = 5554
PROXY_BASE = 8082


def slot_of(serial: str | None) -> str:
    """emulator-5556 -> "5556"."""
    return (serial or "").rsplit("-", 1)[-1] or "0"


def proxy_port(slot: str) -> int:
    """Each device gets its own mitmdump; two slots are two ports apart."""
    try:
        return PROXY_BASE + (int(slot) - CONSOLE_BASE)
    except ValueError:
        return PROXY_BASE


def screen_ch(slot: str) -> str:
    return f"masdojo:lab:screen:{slot}"


def screen_last(slot: str) -> str:
    return f"masdojo:lab:screen:last:{slot}"


def input_q(slot: str) -> str:
    return f"masdojo:lab:input:{slot}"


def flows_key(slot: str) -> str:
    return f"masdojo:lab:flows:{slot}"


def flow_ids_key(slot: str) -> str:
    return f"masdojo:lab:flow_ids:{slot}"


def intercept_key(slot: str) -> str:
    return f"masdojo:lab:intercept:{slot}"


def pending_key(slot: str) -> str:
    return f"masdojo:lab:pending:{slot}"


FLOW_SEQ = "masdojo:lab:flow_seq"  # ids are global, bucket lists are per device
ACTIVE = "masdojo:lab:active"  # the session the agent is preparing/prepared
CMD_Q = "masdojo:lab:cmd"  # RPC requests (prepare, relaunch, repeat, probe, ...)
REPLY = "masdojo:lab:reply:{id}"  # RPC replies
PREP = "masdojo:lab:prep:{session}"  # launch progress for a lab session
DECISION = "masdojo:lab:decision:{id}"  # forward/drop decision for a held flow
SESSION_DEV = "masdojo:lab:session_device"  # hash session -> serial (agent-owned)

SINK = "masdojo:lab:sink"  # hash "METHOD host/path" -> canned response json

# Set by the grader while it drives a device, so the agent doesn't fight it.
DEVICE_BUSY = "masdojo:device:busy"

MAX_FLOWS = 500

# mitmdump ignore_hosts: TLS to anything but the scenario's hosts (the sinkhole
# TLDs) passes through undecrypted.
IGNORE_HOSTS = r"^(?!.*\.(example|test|invalid)(\.(com|net|org))?:\d+$).*:443$"
