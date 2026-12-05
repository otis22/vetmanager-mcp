#!/usr/bin/env bash

set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PREPARE_ROADMAP=0
if [ "${1:-}" = "--prepare-roadmap" ]; then
  PREPARE_ROADMAP=1
  shift
fi

emit() {
  local severity="$1" category="$2" file="$3" lines="$4"
  local problem="$5" why="$6" fix="$7" conf="$8"
  cat <<EOF
- severity: ${severity}
  reviewer: workflow-check
  category: ${category}
  file: ${file}
  lines: "${lines}"
  problem: "${problem}"
  why_it_matters: "${why}"
  suggested_fix: "${fix}"
  confidence: ${conf}
  codex_verdict: null
EOF
}

if [ "$PREPARE_ROADMAP" -eq 1 ]; then
  ARCHIVE_RESULT=$(python3 scripts/archive_roadmap.py 2>&1) || emit_archive_failure=1
  if [ "${emit_archive_failure:-0}" -eq 1 ]; then
    ARCHIVE_RESULT=$(printf '%s' "$ARCHIVE_RESULT" | tr '\n' ';' | tr '"' "'")
    emit high roadmap_archive "Roadmap.md|Roadmap-archive.md" "N/A" \
      "archive_roadmap.py failed: ${ARCHIVE_RESULT}" \
      "A malformed or stale queue cannot be committed safely" \
      "Fix the reported archive invariant, then rerun the workflow check" \
      0.95
  fi
fi
STRUCTURE_RESULT=$(python3 scripts/check_roadmap_structure.py 2>&1) || emit_structure_failure=1
if [ "${emit_structure_failure:-0}" -eq 1 ]; then
  STRUCTURE_RESULT=$(printf '%s' "$STRUCTURE_RESULT" | tr '\n' ';' | tr '"' "'")
  emit high roadmap_structure "Roadmap.md|Roadmap-archive.md" "N/A" \
    "check_roadmap_structure.py failed: ${STRUCTURE_RESULT}" \
    "The queue/archive distribution is structurally invalid" \
    "Fix the reported structure findings before commit" \
    0.95
fi

STAGE="${1:-}"
if [ -z "$STAGE" ]; then
  STAGE=$(grep -oE 'Этап [0-9]+.*in_progress' Roadmap.md 2>/dev/null | grep -oE '[0-9]+' | head -1 || true)
fi

if [ -z "$STAGE" ]; then
  STAGE=$(grep -oE 'Этап [0-9]+.*supervisor_pending' Roadmap.md 2>/dev/null | grep -oE '[0-9]+' | head -1 || true)
fi

if [ -z "$STAGE" ]; then
  STAGE=$(grep -oE 'Этап [0-9]+' Roadmap.md 2>/dev/null | grep -oE '[0-9]+' | sort -n | tail -1 || echo "")
fi

if [ -n "$STAGE" ]; then
  PRD_FILE=$(ls PRD/этап-${STAGE}-*.md 2>/dev/null | head -1 || true)
  if [ -z "$PRD_FILE" ]; then
    emit high missing_prd "Roadmap.md" "N/A" \
      "Stage ${STAGE} referenced but no PRD/этап-${STAGE}-*.md file exists" \
      "CLAUDE.md § 3 requires PRD before implementation" \
      "Create PRD/этап-${STAGE}-*.md with decomposition" \
      0.95
  fi
fi

STAGED_LOC=$(git diff --cached --stat 2>/dev/null | tail -1 | grep -oE '[0-9]+ (insertion|deletion)' | awk '{s+=$1} END {print s+0}')
UNSTAGED_LOC=$(git diff --stat 2>/dev/null | tail -1 | grep -oE '[0-9]+ (insertion|deletion)' | awk '{s+=$1} END {print s+0}')
TOTAL_LOC=$((STAGED_LOC + UNSTAGED_LOC))

if [ "$TOTAL_LOC" -gt 150 ]; then
  emit medium oversize_diff "git" "N/A" \
    "Uncommitted diff size is ${TOTAL_LOC} LOC" \
    "CLAUDE.md § 3 limits subtasks to ≤150 LOC; larger diffs suggest missed decomposition" \
    "Split into smaller commits or reconsider decomposition in PRD" \
    0.75
fi

UNTRACKED_PY=$(git ls-files --others --exclude-standard -- '*.py' 2>/dev/null | grep -v '^tests/' | grep -v '^\.' || true)
if [ -n "$UNTRACKED_PY" ]; then
  FILES_JOINED=$(echo "$UNTRACKED_PY" | tr '\n' ',' | sed 's/,$//')
  emit low untracked_code "${FILES_JOINED}" "N/A" \
    "Untracked Python files not in tests/ or hidden dirs" \
    "Forgotten git add likely" \
    "Run git status and decide git add or .gitignore" \
    0.7
fi

if [ -n "$STAGE" ]; then
  if ! grep -qE "Этап ${STAGE}[[:space:].:]" AssumptionLog.md 2>/dev/null; then
    emit medium missing_assumption "AssumptionLog.md" "N/A" \
      "No entry for Stage ${STAGE} in AssumptionLog.md" \
      "CLAUDE.md § 6 requires AssumptionLog entry on completion" \
      "Add section 'Этап ${STAGE}: ...' with decisions and assumptions" \
      0.8
  fi
fi

if [ -n "$STAGE" ]; then
  STAGE_LINE=$(python3 scripts/find_roadmap_stage.py "$STAGE" 2>/dev/null || true)
  if ! echo "$STAGE_LINE" | grep -qE '\b(done|in_progress|supervisor_pending|stop|todo)\b'; then
    emit low roadmap_status_missing "Roadmap.md" "N/A" \
      "Stage ${STAGE} line has no explicit status marker" \
      "Roadmap.md is the single source of queue status" \
      "Add 'done' / 'in_progress' / 'stop' marker" \
      0.7
  fi
fi

if [ "$TOTAL_LOC" -gt 0 ]; then
  emit low tests_reminder "tests/" "N/A" \
    "Uncommitted code changes detected (${TOTAL_LOC} LOC)" \
    "CLAUDE.md § 9 requires running the test suite before commit" \
    "Run: docker compose --profile test run --rm test" \
    0.5
fi

WRITE_TOOL_DIFF=$(git diff --cached -- tools/ 2>/dev/null; git diff -- tools/ 2>/dev/null)
if printf '%s' "$WRITE_TOOL_DIFF" | grep -qE '^\+.*crud_(update|create)'; then
  if [ -n "$STAGE" ] && ! awk -v s="$STAGE" '
        $0 ~ "^## Этап " s "([^0-9]|$)" {inside=1; next}
        inside && /^## / {exit}
        inside {print}
      ' AssumptionLog.md 2>/dev/null | grep -qiE 'жив(ой|ая|ым) (вызов|проверк)|devtr6|devslon67|opt_in_real|live call'; then
    emit high missing_live_call "AssumptionLog.md" "N/A" \
      "Stage ${STAGE} changes a write-path tool but AssumptionLog records no live call" \
      "CLAUDE.md 6.1: mocks encode the author belief about the contract; only a real call checks it" \
      "Call the changed tool on the test stand and record status code and body in AssumptionLog" \
      0.8
  fi
fi

DONE_STAGES=$({ grep -oE '^## Этап [0-9]+\.[^\n]*`done`' Roadmap.md 2>/dev/null; grep -oE '^## Этап [0-9]+\.[^\n]*`done`' Roadmap-archive.md 2>/dev/null; } | grep -oE '^## Этап [0-9]+' | grep -oE '[0-9]+' | sort -nu || true)
if [ -n "$DONE_STAGES" ]; then
  MISSING_LOG_STAGES=""
  for S in $DONE_STAGES; do
    if ! grep -qE "^#+ Этап ${S}([^0-9]|\$)" AssumptionLog.md 2>/dev/null; then
      MISSING_LOG_STAGES="${MISSING_LOG_STAGES}${S},"
    fi
  done
  MISSING_LOG_STAGES="${MISSING_LOG_STAGES%,}"
  if [ -n "$MISSING_LOG_STAGES" ]; then
    emit high missing_assumption_bulk "AssumptionLog.md" "N/A" \
      "Done stages without AssumptionLog entries: ${MISSING_LOG_STAGES}" \
      "CLAUDE.md § 6 mandates AssumptionLog entry per stage; bulk gaps mean review auditability broken" \
      "Backfill '## Этап N' sections for each listed stage" \
      0.95
  fi
fi

PRD_GOAL_REQUIRED_FROM=293
for PRD in PRD/этап-*.md; do
  [ -f "$PRD" ] || continue
  BASENAME=$(basename "$PRD")
  STAGE_NUM=$(printf '%s' "$BASENAME" | sed -nE 's/^этап-([0-9]+).*/\1/p')
  [ -n "$STAGE_NUM" ] || continue
  if [ "$STAGE_NUM" -lt "$PRD_GOAL_REQUIRED_FROM" ]; then
    continue
  fi
  if ! grep -qiE '^## Цель' "$PRD" 2>/dev/null; then
    emit low prd_missing_section "$PRD" "N/A" \
      "PRD ${BASENAME} has no '## Цель' section" \
      "CLAUDE.md § 3 mandates PRD with goal + decomposition" \
      "Add '## Цель' section (or '## Context' if retroactive)" \
      0.65
  fi
done

PENDING_COMMITS=$(grep -nE '^\*\*Commit\*\*:[[:space:]]*\(pending\)' AssumptionLog.md 2>/dev/null | head -5 || true)
if [ -n "$PENDING_COMMITS" ]; then
  PENDING_COUNT=$(echo "$PENDING_COMMITS" | wc -l)
  emit medium pending_commit_sha "AssumptionLog.md" "N/A" \
    "AssumptionLog has ${PENDING_COUNT} entries with Commit: (pending) — recent stages missing SHA backfill" \
    "Audit trail broken; future super-reviews cannot correlate AssumptionLog to git history" \
    "Replace (pending) with actual commit SHA after each commit; or backfill via scripts" \
    0.9
fi

ACTIVE_VERDICTS=$(grep -lE '\*\*[Dd]o not merge\*\*' artifacts/review/*.md 2>/dev/null || true)
if [ -n "$ACTIVE_VERDICTS" ]; then
  for V in $ACTIVE_VERDICTS; do
    if ! grep -qiE 'Resolution|superseded|resolved' "$V" 2>/dev/null; then
      emit medium unresolved_review "$V" "N/A" \
        "Review artifact carries active 'Do not merge' verdict without resolution note" \
        "Blocker-level verdict on merged code misleads future readers and tooling" \
        "Add '## Resolution' section listing which stages closed which findings, mark as superseded" \
        0.85
    fi
  done
fi

exit 0
