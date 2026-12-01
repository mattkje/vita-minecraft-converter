#!/bin/bash
# Decrypted GAMEDATA.bin -> Java Edition world for the given server.jar's version.
# usage: convert.sh <GAMEDATA.bin> <server.jar> <output world dir> [--name "World"] [--player NAME] [--no-border] --accept-eula
set -euo pipefail
here=$(dirname "$(realpath "$0")")
gamedata=$1 jar=$2 out=$3; shift 3
eula=; opts=()
for a in "$@"; do [ "$a" = --accept-eula ] && eula=$a || opts+=("$a"); done
[ -n "$eula" ] || { echo "Pass --accept-eula: the last step runs the vanilla server (https://aka.ms/MinecraftEULA)." >&2; exit 1; }
[ -e "$out" ] && { echo "$out already exists" >&2; exit 1; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
[ -f "$here/tables/mc112_items.json" ] || "$here/tools/fetch_tables.sh"
python3 -I "$here/tools/unpack_vita.py" "$gamedata" "$work/unpacked" > "$work/unpack.log"
tail -n +2 "$work/unpack.log" | head -3
python3 -I "$here/tools/to_java.py" "$work/unpacked" "$work/java11" --tables "$here/tables" "${opts[@]}"
cp -r "$work/java11" "$out"; rm "$out/patches.json"
"$here/tools/upgrade.sh" "$jar" "$out" --accept-eula
python3 -I "$here/tools/apply_patches.py" "$out" "$work/java11/patches.json"
cp -r "$work/java11" "$out.java11"   # kept for make_player.py
echo "done: $out (1.11 intermediate kept in $out.java11)"
