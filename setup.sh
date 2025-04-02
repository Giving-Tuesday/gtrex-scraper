#!/bin/bash

# Apply the patch to fix the config package version
echo "Applying patch to translation-server..."
cd translation-server
git apply ../translation-server-config-fix.patch

# Install dependencies
echo "Installing dependencies..."
npm install

echo "Setup complete! The translation-server should now work with your Node.js version."
