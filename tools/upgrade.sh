#!/bin/bash
# Runs a vanilla Minecraft server once with --forceUpgrade on a world, then stops it.
# usage: upgrade.sh <server.jar> <world dir> [--accept-eula]
# Running the server means accepting the Minecraft EULA (https://aka.ms/MinecraftEULA);
# pass --accept-eula to confirm you do. The world is upgraded in place, so pass a copy.
set -euo pipefail
jar=$(realpath "$1"); world=$(realpath "$2")
[ "${3:-}" = --accept-eula ] || { echo "Pass --accept-eula to accept the Minecraft EULA (https://aka.ms/MinecraftEULA)." >&2; exit 1; }
run=$(mktemp -d)
trap 'rm -rf "$run"' EXIT
echo eula=true > "$run/eula.txt"
printf 'level-name=%s\nserver-ip=127.0.0.1\nserver-port=25599\nonline-mode=false\nmax-players=1\nview-distance=4\nsimulation-distance=4\n' "$(basename "$world")" > "$run/server.properties"
cd "$run"
mkfifo in.fifo; exec 3<>in.fifo
java -Xmx3G -jar "$jar" --nogui --forceUpgrade --universe "$(dirname "$world")" --world "$(basename "$world")" <in.fifo > server.log 2>&1 &
pid=$!
until grep -q -E 'Done \(|Failed to start' server.log 2>/dev/null || ! kill -0 $pid 2>/dev/null; do sleep 2; done
echo stop >&3
wait $pid || true
grep -E 'Upgrade done|Done \(' server.log || { cat server.log; exit 1; }
rm -f "$world/session.lock"
