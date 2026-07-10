#!/usr/bin/env bash
# =============================================================================
# eks-reattach.sh —— EKS 重建後「回接 workload」一鍵腳本（Phase 3 Step 2）。
#
# 前置：terraform apply 已把 cluster octest-eks + node group 建好、node Ready。
#       （那步 billable，留給人工跑，不在這支腳本裡。）
#
# 這支腳本做的事（全冪等，可重複跑）：
#   a. 接 kubeconfig（寫本機 ~/.kube/config，指向新叢集）
#   b. 抓「新的」cluster SG（每次重建會變）
#   c. 放行 cluster SG → RDS(5432) + ElastiCache(6379)
#   d. start RDS（backend 的 wait-for-pg initContainer 需要它先活）
#   e. secrets：judge-rbac(建 judge ns) → secrets.yaml(含 WORKER_SECRET) → aws-creds(取自 ~/.aws)
#   f. vpc-cni 轉 managed addon，開 NetworkPolicy enforce（standard 模式）
#   g. apply workload：networkpolicy + backend + judge-worker
#   h. 等 backend rollout，印出 NLB DNS
#
# 用法：
#   ./scripts/eks-reattach.sh
#   PROFILE=lab REGION=us-east-1 ./scripts/eks-reattach.sh
#
# 需要：aws、kubectl、jq，且 ~/.aws/credentials 的 PROFILE 是「當前有效」的 Learner Lab 憑證。
# =============================================================================
set -euo pipefail

PROFILE="${PROFILE:-learnerlab}"
REGION="${REGION:-us-east-1}"
CLUSTER="${CLUSTER:-octest-eks}"
RDS_ID="${RDS_ID:-octest-db}"
RDS_SG="${RDS_SG:-sg-022bb9dbdde9f1c42}"      # RDS 的 SG（持久、不隨 EKS 重建變）
CACHE_SG="${CACHE_SG:-sg-05de5c245d3b26c79}"  # ElastiCache 的 SG（持久）
K8S_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/k8s"
AWS=(aws --profile "$PROFILE" --region "$REGION")

say() { printf '\n\033[1;36m▶ %s\033[0m\n' "$*"; }
ok()  { printf '  \033[1;32m✓ %s\033[0m\n' "$*"; }
warn(){ printf '  \033[1;33m! %s\033[0m\n' "$*"; }
die() { printf '  \033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

for bin in aws kubectl jq; do command -v "$bin" >/dev/null || die "缺工具：$bin"; done

# ── a. kubeconfig ─────────────────────────────────────────────────────────────
say "a. 接 kubeconfig（本機 ~/.kube/config 指向 ${CLUSTER}）"
"${AWS[@]}" eks update-kubeconfig --name "$CLUSTER" >/dev/null
kubectl get nodes -o wide || die "kubectl 連不上叢集（node 還沒 Ready？）"
ok "kubeconfig 已更新、節點可見"

# ── b. 新 cluster SG ─────────────────────────────────────────────────────────
say "b. 抓新的 cluster security group id"
CLUSTER_SG=$("${AWS[@]}" eks describe-cluster --name "$CLUSTER" \
  --query 'cluster.resourcesVpcConfig.clusterSecurityGroupId' --output text)
[ -n "$CLUSTER_SG" ] && [ "$CLUSTER_SG" != "None" ] || die "抓不到 cluster SG"
ok "cluster SG = $CLUSTER_SG"

# ── c. 放行 RDS / ElastiCache（冪等：Duplicate 視為已存在）──────────────────
authorize() { # $1=target-sg $2=port $3=label
  local out
  if out=$("${AWS[@]}" ec2 authorize-security-group-ingress \
        --group-id "$1" --protocol tcp --port "$2" --source-group "$CLUSTER_SG" 2>&1); then
    ok "$3：已放行 $CLUSTER_SG → :$2"
  elif grep -q 'Duplicate' <<<"$out"; then
    ok "$3：規則已存在，略過"
  else
    die "$3 放行失敗：$out"
  fi
}
say "c. 放行 cluster SG 連 RDS / ElastiCache"
authorize "$RDS_SG"   5432 "RDS"
authorize "$CACHE_SG" 6379 "ElastiCache"

# ── d. start RDS（backend initContainer 等它）────────────────────────────────
say "d. 啟動 RDS（backend wait-for-pg 需要）"
state=$("${AWS[@]}" rds describe-db-instances --db-instance-identifier "$RDS_ID" \
  --query 'DBInstances[0].DBInstanceStatus' --output text)
case "$state" in
  available) ok "RDS 已是 available" ;;
  starting)  ok "RDS 啟動中" ;;
  stopped)   "${AWS[@]}" rds start-db-instance --db-instance-identifier "$RDS_ID" >/dev/null
             ok "已送出 start（要等幾分鐘才 available）" ;;
  *)         warn "RDS 目前 ${state}，無法自動 start，請人工確認" ;;
esac

# ── e. secrets ───────────────────────────────────────────────────────────────
say "e. 套用 RBAC + secrets"
kubectl apply -f "$K8S_DIR/judge-rbac.yaml"          # 先建 judge ns（worker-secret 要它）
kubectl apply -f "$K8S_DIR/secrets.yaml"             # postgres / backend-secrets(含 WORKER_SECRET) / worker-secret
AKID=$("${AWS[@]}" configure get aws_access_key_id)
SAK=$("${AWS[@]}" configure get aws_secret_access_key)
TOK=$("${AWS[@]}" configure get aws_session_token)
[ -n "$AKID" ] && [ -n "$TOK" ] || die "從 profile $PROFILE 撈不到憑證（aws-creds 需要）"
kubectl create secret generic aws-creds -n default \
  --from-literal=AWS_ACCESS_KEY_ID="$AKID" \
  --from-literal=AWS_SECRET_ACCESS_KEY="$SAK" \
  --from-literal=AWS_SESSION_TOKEN="$TOK" \
  --dry-run=client -o yaml | kubectl apply -f -        # 冪等：存在就更新
ok "secrets 就緒（含補好的 WORKER_SECRET + 新 aws-creds）"

# ── f. vpc-cni managed addon：開 NetworkPolicy enforce（standard）────────────
say "f. vpc-cni 轉 managed addon + 開 NetworkPolicy（standard 模式）"
CFG='{"enableNetworkPolicy":"true","env":{"NETWORK_POLICY_ENFORCING_MODE":"standard"}}'
if "${AWS[@]}" eks describe-addon --cluster-name "$CLUSTER" --addon-name vpc-cni >/dev/null 2>&1; then
  "${AWS[@]}" eks update-addon --cluster-name "$CLUSTER" --addon-name vpc-cni \
    --configuration-values "$CFG" --resolve-conflicts OVERWRITE >/dev/null
  ok "addon 已存在 → update（開 netpol enforce）"
else
  "${AWS[@]}" eks create-addon --cluster-name "$CLUSTER" --addon-name vpc-cni \
    --configuration-values "$CFG" --resolve-conflicts OVERWRITE >/dev/null
  ok "addon 已建立（managed vpc-cni + netpol enforce）"
fi

# ── g. workload ──────────────────────────────────────────────────────────────
say "g. 套用 workload（networkpolicy + backend + judge-worker）"
kubectl apply -f "$K8S_DIR/judge-networkpolicy.yaml"
kubectl apply -f "$K8S_DIR/backend.yaml"
kubectl apply -f "$K8S_DIR/judge-worker.yaml"
ok "workload 已 apply"

# ── h. 等 backend ready，印 NLB DNS ─────────────────────────────────────────
say "h. 等 backend rollout（含 wait-for-pg 等 RDS）"
kubectl rollout status deploy/backend -n default --timeout=600s || \
  warn "backend 尚未 ready，可能在等 RDS available 或拉 image；用 kubectl get pods 觀察"
NLB=$(kubectl get svc backend -n default -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null || true)

printf '\n\033[1;32m════════ 回接完成 ════════\033[0m\n'
if [ -n "$NLB" ]; then
  printf 'NLB DNS  : \033[1m%s\033[0m\n' "$NLB"
  printf '對外測試 : curl http://%s:8000/health\n' "$NLB"
  printf 'frontend : 把 CF 後台 BACKEND_URL 改成 http://%s:8000\n' "$NLB"
  printf 'e2e      : BACKEND=http://%s:8000 ./scripts/e2e/judge-chain-smoke.sh\n' "$NLB"
else
  warn "NLB DNS 還沒生出來（CCM 開 NLB 要 1-2 分），稍後 kubectl get svc backend -n default 再看"
fi
