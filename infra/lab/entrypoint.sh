#!/bin/sh
# Bring the lab's services onto this container's loopback, where the tools
# expect them: the host's adb server (adb and frida both dial 127.0.0.1:5037),
# and the live targets at the same localhost ports the task briefs use.
ADB_HOST="${ADB_HOST:-host.docker.internal}"
socat TCP-LISTEN:5037,bind=127.0.0.1,reuseaddr,fork "TCP:${ADB_HOST}:5037" &
socat TCP-LISTEN:8091,bind=127.0.0.1,reuseaddr,fork TCP:vulnapi:8091 &
socat TCP-LISTEN:8090,bind=127.0.0.1,reuseaddr,fork TCP:vulnapi:8091 &
exec "$@"
