#!/bin/bash
# Chat's installer (plugin.conf): builds soju and sojuctl from their pinned commit (backend/build-poc.sh: soju publishes
# only source) into ~/.cache/nightdrive/chat/bin, where Chat looks for them, and puts Chat among the apps. Safe to run
# again: a soju already built at the pinned tag isn't built again.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

rpm -q python3 golang git gcc >/dev/null 2>&1 || sudo dnf install -y python3 golang git gcc
backend/build-poc.sh --soju-only
bin/chat install
echo "Chat is ready (a preview): chat, or Chat in the launcher, opens it, and ? in it lists the keys."
