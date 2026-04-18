#!/bin/bash
echo "🔍 Starting TruthScan v3.0 (Zero-API Edition)..."

cd backend
python -m venv venv 2>/dev/null || true
source venv/bin/activate
pip install -r requirements.txt -q
uvicorn main:app --reload --port 8000 &
BACKEND_PID=$!
cd ..

sleep 3

cd frontend
npm install -q
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "✅ TruthScan running — NO API KEY REQUIRED"
echo "   Frontend → http://localhost:5173"
echo "   Backend  → http://localhost:8000"
echo "   Health   → http://localhost:8000/health"
echo ""
echo "Press Ctrl+C to stop."
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; echo 'Stopped.'; exit" INT
wait
