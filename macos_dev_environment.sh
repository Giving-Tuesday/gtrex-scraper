#!/bin/bash
#
# macOS Development Environment Launcher for GTRex Scraper
# 
# IMPORTANT: This script is macOS-only as it uses:
#  - osascript (AppleScript)
#  - Either iTerm2 or Terminal app
#
# It will automatically:
#  1. Open a terminal with the project in VSCode
#  2. Start Jupyter notebook in the first tab/window
#  3. Start the translation server in the second tab/window
#  4. Set up log monitoring in the third tab/window

# Get the absolute path of the script directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TRANSLATION_SERVER_DIR="$SCRIPT_DIR/translation-server"

# Check if iTerm is installed
if osascript -e 'exists application "iTerm"' &>/dev/null; then
    echo "Using iTerm..."
    # Use iTerm
    osascript <<EOF
    tell application "iTerm"
        activate
        set newWindow to (create window with default profile)

        tell current session of newWindow
            write text "cd \"$SCRIPT_DIR\" && code . && poetry run jupyter-notebook"
        end tell

        tell newWindow
            create tab with default profile
            tell current session
                write text "cd \"$TRANSLATION_SERVER_DIR\" && poetry run npm start"
            end tell

            create tab with default profile
            tell current session
                write text "cd \"$SCRIPT_DIR\" && echo > scraper.log && clear && tail -f scraper.log"
            end tell
        end tell
    end tell
EOF
else
    echo "Using Terminal..."
    # Use default Terminal app
    osascript <<EOF
    tell application "Terminal"
        activate
        
        # First window - Jupyter notebook
        do script "cd \"$SCRIPT_DIR\" && code . && poetry run jupyter-notebook"
        
        # Second window - Translation server
        do script "cd \"$TRANSLATION_SERVER_DIR\" && poetry run npm start"
        
        # Third window - Log monitoring
        do script "cd \"$SCRIPT_DIR\" && echo > scraper.log && clear && tail -f scraper.log"
    end tell
EOF
fi
