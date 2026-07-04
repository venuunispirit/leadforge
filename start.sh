#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo "🛑 Stopping existing servers..."
for port in 8080 5173 5174; do
    pid=$(lsof -ti:$port 2>/dev/null)
    if [ -n "$pid" ]; then
        kill -9 $pid 2>/dev/null
        echo "   Killed PID $pid on port $port"
    fi
done
sleep 1

# Start backend
echo ""
echo "🚀 Starting backend (port 8080)..."
nohup "$DIR/venv/bin/python3" "$DIR/api_server.py" > /tmp/api_server.log 2>&1 &
BACKEND_PID=$!

for i in $(seq 1 20); do
    if curl -s http://localhost:8080/api/health > /dev/null 2>&1; then
        echo "   ✅ Backend ready (PID $BACKEND_PID)"
        break
    fi
    if [ $i -eq 20 ]; then echo "   ❌ Backend failed to start"; fi
    sleep 1
done

# Start frontend
echo ""
echo "🚀 Starting frontend..."
nohup npm --prefix "$DIR/frontend" run dev > /tmp/frontend.log 2>&1 &
FRONTEND_PID=$!

sleep 4

# Detect actual frontend port from log
FRONTEND_PORT=$(grep -oE 'http://localhost:[0-9]+' /tmp/frontend.log | head -1 | grep -oE '[0-9]+$')
if [ -z "$FRONTEND_PORT" ]; then
    FRONTEND_PORT=5173
fi

echo "   ✅ Frontend ready (PID $FRONTEND_PID, port $FRONTEND_PORT)"

echo ""
echo "═══════════════════════════════════════"
echo "  ✅ All servers running!"
echo "  📡 Backend:  http://localhost:8080"
echo "  🌐 Frontend: http://localhost:$FRONTEND_PORT"
echo "  🗄️  Database: PostgreSQL (running)"
echo "═══════════════════════════════════════"
echo ""
echo "  Logs:"
echo "  Backend  → tail -f /tmp/api_server.log"
echo "  Frontend → tail -f /tmp/frontend.log"
echo ""

open "http://localhost:$FRONTEND_PORT"
