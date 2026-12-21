#!/bin/sh
# Read-only checks for the Ubuntu VM. Nothing is installed by this script.
echo '--- Operating system ---'
lsb_release -ds 2>/dev/null || head -n 3 /etc/os-release
echo '--- Python ---'
python3 --version 2>&1 || true
echo '--- pip ---'
python3 -m pip --version 2>&1 || true
echo '--- Python venv ---'
python3 -m venv --help >/dev/null 2>&1 && echo 'Available' || echo 'Missing'
echo '--- Node and npm ---'
node --version 2>&1 || true
npm --version 2>&1 || true
echo '--- Docker and Compose ---'
docker --version 2>&1 || true
docker compose version 2>&1 || true
echo '--- Clock synchronization ---'
timedatectl status 2>&1 | grep -E 'System clock synchronized|NTP service|Time zone' || true
echo '--- Dhan DNS ---'
getent hosts api-feed.dhan.co || true
