#!/bin/bash

# Install backend dependencies
pip install -r requirements.txt

# Start backend
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
