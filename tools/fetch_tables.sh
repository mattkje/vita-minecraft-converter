#!/bin/bash
# Downloads the Java 1.12 numeric item/block ID tables (PrismarineJS minecraft-data, MIT) into tables/.
set -euo pipefail
dir="${1:-$(dirname "$0")/../tables}"
mkdir -p "$dir"
for f in items blocks; do
  curl -sfL "https://raw.githubusercontent.com/PrismarineJS/minecraft-data/master/data/pc/1.12/$f.json" -o "$dir/mc112_$f.json"
done
echo "tables in $dir"
