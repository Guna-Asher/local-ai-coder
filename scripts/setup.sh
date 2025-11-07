#!/bin/bash

echo "Setting up Local AI Coder Platform..."

# Install Python dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Setup frontend
cd frontend
npm install
cd ..

# Make data directories writable
chmod -R 755 data/

echo "Setup complete!"
echo "To start: ./scripts/start.sh"
