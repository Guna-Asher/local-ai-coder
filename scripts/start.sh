#!/bin/bash

# Start backend and frontend in parallel
echo "Starting Local AI Coder Platform..."

# Start backend
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &

# Start frontend
cd frontend && npm run dev &

echo "Backend: http://localhost:8000"
echo "Frontend: http://localhost:3000"
echo "API docs: http://localhost:8000/docs"
