#!/usr/bin/env bash
# =============================================================================
# judge-chain-smoke.sh —— 對「活的後端」送一題判題，驗證全鏈路打通。
#
# 走完整判題大動脈：backend → Redis 隊列 → judge-worker → K8s Job → sandbox →
#                    callback → backend 寫回結果。不經前端、純 API，最穩。
#
# 用法：
#   BACKEND=http://<NLB-DNS>:8000 ./judge-chain-smoke.sh
#   # 或本地：BACKEND=http://localhost:8000 ./judge-chain-smoke.sh
#
# 前置：後端已 seed（init_db + seed_e2e_candidate），存在 demo_candidate 帳號
#       與「Demo Exam (happy path)」這張 Ongoing 考試（兩數相加 demo 題）。
# 需要：curl、jq。
# =============================================================================
set -euo pipefail

BACKEND="${BACKEND:?請設定 BACKEND，例如 BACKEND=http://<NLB-DNS>:8000}"
USERNAME="${USERNAME:-demo_candidate}"
PASSWORD="${PASSWORD:-password123}"
EXAM_TITLE="${EXAM_TITLE:-Demo Exam (happy path)}"
SOURCE='a, b = map(int, input().split())
print(a + b)'
POLL_TIMEOUT="${POLL_TIMEOUT:-90}"   # 最多等幾秒（含冷啟動拉 sandbox image）

api="$BACKEND/api/v1"
say() { printf '\n\033[1;36m▶ %s\033[0m\n' "$*"; }
ok()  { printf '  \033[1;32m✓ %s\033[0m\n' "$*"; }
die() { printf '  \033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

# ── 1. health ────────────────────────────────────────────────────────────────
say "1/5 health check"
code=$(curl -fsS -o /dev/null -w '%{http_code}' "$BACKEND/health") || die "health 連不上"
[ "$code" = "200" ] && ok "GET /health → 200" || die "health 回 $code"

# ── 2. login（form-urlencoded）───────────────────────────────────────────────
say "2/5 login as $USERNAME"
TOKEN=$(curl -fsS -X POST "$api/auth/login" \
  -d "username=$USERNAME" --data-urlencode "password=$PASSWORD" \
  | jq -r '.access_token // empty')
[ -n "$TOKEN" ] || die "登入失敗（拿不到 access_token）"
ok "拿到 access token"
AUTH=(-H "Authorization: Bearer $TOKEN")

# ── 3. 找 Ongoing 考試 exam_id ───────────────────────────────────────────────
say "3/5 找考試「${EXAM_TITLE}」"
EXAM_ID=$(curl -fsS "${AUTH[@]}" "$api/exams/" \
  | jq -r --arg t "$EXAM_TITLE" '.[] | select(.title==$t) | .id' | head -1)
[ -n "$EXAM_ID" ] || die "找不到考試「${EXAM_TITLE}」（seed 過了嗎？）"
ok "exam_id = $EXAM_ID"

# ── 4. start exam 拿 problem_id，再 submit ───────────────────────────────────
say "4/5 start exam + 提交兩數相加正解"
PROBLEM_ID=$(curl -fsS -X POST "${AUTH[@]}" "$api/exams/$EXAM_ID/start" \
  | jq -r '(.problems // .exam_problems // [])[0] | (.problem_id // .id)')
[ -n "$PROBLEM_ID" ] && [ "$PROBLEM_ID" != "null" ] || die "start 後抓不到 problem_id"
ok "problem_id = $PROBLEM_ID"

SUB_ID=$(jq -nc --argjson pid "$PROBLEM_ID" --arg eid "$EXAM_ID" --arg src "$SOURCE" \
  '{problem_id:$pid, exam_id:$eid, language:"python", source_code:$src, submission_type:"OFFICIAL"}' \
  | curl -fsS -X POST "${AUTH[@]}" -H 'Content-Type: application/json' \
      --data @- "$api/submissions/" \
  | jq -r '.id')
[ -n "$SUB_ID" ] && [ "$SUB_ID" != "null" ] || die "提交失敗（拿不到 submission id）"
ok "submission_id = ${SUB_ID}（已進判題隊列）"

# ── 5. 輪詢結果直到判完 ──────────────────────────────────────────────────────
say "5/5 輪詢判題結果（最多 ${POLL_TIMEOUT}s）"
deadline=$(( $(date +%s) + POLL_TIMEOUT ))
while :; do
  STATUS=$(curl -fsS "${AUTH[@]}" "$api/submissions/$SUB_ID" | jq -r '.status')
  printf '  ... status=%s\n' "$STATUS"
  case "$STATUS" in
    AC) ok "判題 AC — 全鏈路打通 🎉"; exit 0 ;;
    Pending|Judging|Running|"") : ;;   # 還在跑
    *) die "判題結果非 AC：${STATUS}（鏈路通了但答案/環境有問題，看 worker log）" ;;
  esac
  [ "$(date +%s)" -lt "$deadline" ] || die "逾時：${POLL_TIMEOUT}s 內沒判完（最後 status=${STATUS}）"
  sleep 3
done
