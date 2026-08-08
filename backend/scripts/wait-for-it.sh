#!/usr/bin/env bash
# wait-for-it.sh — 等待 host:port 可用后执行命令
# 用法: wait-for-it.sh host:port [-t timeout] [-- command args]
# 兼容: bash (用 /dev/tcp) 或 sh (回退到 nc/timeout)

TIMEOUT=15
QUIET=0

while [[ $# -gt 0 ]]; do
    case $1 in
        -t) TIMEOUT="$2"; shift 2 ;;
        -q) QUIET=1; shift ;;
        --) shift; break ;;
        *) HOST="$1"; PORT="${HOST#*:}"; HOST="${HOST%:*}"; shift ;;
    esac
done

if [ -z "$HOST" ] || [ -z "$PORT" ]; then
    echo "Usage: wait-for-it.sh host:port [-t timeout] [-- command]"
    exit 1
fi

START=$(date +%s 2>/dev/null || echo 0)

# 探测方法：优先 bash /dev/tcp，失败则用 nc
_probe() {
    # 方法 1: bash built-in /dev/tcp
    if (echo > /dev/tcp/$HOST/$PORT) >/dev/null 2>&1; then
        return 0
    fi
    # 方法 2: nc (netcat)
    if command -v nc >/dev/null 2>&1; then
        nc -z -w 1 "$HOST" "$PORT" >/dev/null 2>&1 && return 0
    fi
    return 1
}

while true; do
    if _probe; then
        break
    fi

    # 如果 date 不可用，用循环计数
    if [ "$START" = "0" ]; then
        if [ $TIMEOUT -le 0 ]; then
            echo "wait-for-it: timeout waiting for $HOST:$PORT"
            exit 1
        fi
        TIMEOUT=$((TIMEOUT - 1))
    else
        NOW=$(date +%s 2>/dev/null || echo 0)
        if [ $((NOW - START)) -ge $TIMEOUT ]; then
            echo "wait-for-it: timeout after ${TIMEOUT}s waiting for $HOST:$PORT"
            exit 1
        fi
    fi
    sleep 1
done

[ $QUIET -eq 0 ] && echo "wait-for-it: $HOST:$PORT is available"

exec "$@"
