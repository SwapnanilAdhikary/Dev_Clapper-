#!/bin/bash
set -e

PLIST_NAME="com.wake_up.clap.plist"
DEST="$HOME/Library/LaunchAgents/$PLIST_NAME"

if [ -f "$DEST" ]; then
    echo "Unloading LaunchAgent..."
    launchctl unload "$DEST" 2>/dev/null || true
    rm "$DEST"
    echo "Clap daemon uninstalled."
else
    echo "LaunchAgent not found. Nothing to uninstall."
fi
