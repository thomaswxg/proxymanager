#!/usr/bin/env bash
set -uo pipefail

API="https://api.github.com"
auth=(-H "Authorization: Bearer ${GH_TOKEN}" -H "Accept: application/vnd.github+json" -H "X-GitHub-Api-Version: 2022-11-28")

for pkg in proxymanager-api proxymanager-web; do
  echo "===== ${pkg} ====="
  echo "-- list versions --"
  body=$(curl -sS "${auth[@]}" "${API}/user/packages/container/${pkg}/versions?per_page=100")
  echo "${body}" | head -c 400; echo
  ids=$(echo "${body}" | jq -r ".[].id // empty" 2>/dev/null || true)
  for id in ${ids}; do
    code=$(curl -sS -o /dev/null -w "%{http_code}" -X DELETE "${auth[@]}" "${API}/user/packages/container/${pkg}/versions/${id}")
    echo "delete version ${id}: ${code}"
  done
  code=$(curl -sS -o /dev/null -w "%{http_code}" -X DELETE "${auth[@]}" "${API}/user/packages/container/${pkg}")
  echo "delete package ${pkg}: ${code}"
done
