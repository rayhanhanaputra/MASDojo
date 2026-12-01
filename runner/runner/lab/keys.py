"""Redis keys shared by the lab agent (host, next to the emulator) and the backend.

The backend mirrors these in `backend/app/services/lab_bridge.py`. Keep in sync.
"""

AGENT = "masdojo:lab:agent"  # agent heartbeat (json, short TTL)
VIEWERS = "masdojo:lab:viewers"  # set while a browser watches the screen
SCREEN_CH = "masdojo:lab:screen"  # pubsub: JPEG frames
SCREEN_LAST = "masdojo:lab:screen:last"  # last JPEG, so a new viewer paints at once
INPUT_Q = "masdojo:lab:input"  # touch / key / text events from the browser
CMD_Q = "masdojo:lab:cmd"  # RPC requests (prepare, relaunch, repeat, probe, ...)
REPLY = "masdojo:lab:reply:{id}"  # RPC replies
PREP = "masdojo:lab:prep:{session}"  # launch progress for a lab session
ACTIVE = "masdojo:lab:active"  # the session the device is currently prepared for

FLOW_SEQ = "masdojo:lab:flow_seq"
FLOW_IDS = "masdojo:lab:flow_ids"  # list of flow ids, oldest first
FLOWS = "masdojo:lab:flows"  # hash: id -> flow json
INTERCEPT = "masdojo:lab:intercept"  # "1" when intercept is on
PENDING = "masdojo:lab:pending"  # set of flow ids held by intercept
DECISION = "masdojo:lab:decision:{id}"  # forward/drop decision for a held flow

SINK = "masdojo:lab:sink"  # hash "METHOD host/path" -> canned response json

# Set by the grader while it drives the device, so the agent doesn't fight it
# (re-applying the lab proxy mid-grade, relaunching the app...).
DEVICE_BUSY = "masdojo:device:busy"

MAX_FLOWS = 500

# mitmdump ignore_hosts: TLS to anything but the scenario's hosts (the sinkhole
# TLDs) passes through undecrypted.
IGNORE_HOSTS = r"^(?!.*\.(example|test|invalid)(\.(com|net|org))?:\d+$).*:443$"
