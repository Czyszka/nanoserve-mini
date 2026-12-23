#!/bin/sh
# Use the isolated .NET 9 root only when the nearest global.json requests SDK 9.x.
d=$(pwd -P)
while [ "$d" != "/" ]; do
  if [ -f "$d/global.json" ]; then
    if grep -Eq '"version"[[:space:]]*:[[:space:]]*"9\.' "$d/global.json"; then
      exec /usr/share/dotnet9/dotnet "$@"
    fi
    break
  fi
  d=$(dirname "$d")
done
exec /usr/share/dotnet/dotnet "$@"
