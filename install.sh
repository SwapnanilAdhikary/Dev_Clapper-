#!/bin/bash
set -e

PLIST_NAME="com.wake_up.clap.plist"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="$HOME/.wake_up"
DEST="$HOME/Library/LaunchAgents/$PLIST_NAME"

# Unload existing service if present
launchctl unload "$DEST" 2>/dev/null || true

# Install dependencies
echo "Installing Python dependencies..."
pip3 install -r "$SCRIPT_DIR/requirements.txt"

# Copy daemon files to ~/.wake_up/ (avoids macOS Desktop sandbox issues)
echo "Copying files to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
cp "$SCRIPT_DIR/clap_daemon.py" "$INSTALL_DIR/"
cp "$SCRIPT_DIR/config.yaml" "$INSTALL_DIR/"

# Copy plist
echo "Installing LaunchAgent..."
cp "$SCRIPT_DIR/$PLIST_NAME" "$DEST"

# Load the service
launchctl load "$DEST"

echo "Done! The clap daemon is now running."
echo "Check logs at: ~/Library/Logs/wake_up.log"
echo ""
echo "IMPORTANT: If this is your first time, run the daemon manually first"
echo "to grant microphone permission:"
echo "  python3 $INSTALL_DIR/clap_daemon.py"
