#!/usr/bin/env bash
set -euo pipefail

classify_paths() {
  local approved_bootstrap="$1" allow_empty="$2"
  local seen_any=false needs_deploy=false path=""

  while IFS= read -r -d '' path; do
    seen_any=true
    case "${path}" in
      ''|/*|*//*|*\\*|./*|../*|*/./*|*/../*|*/.|*/..|*[[:cntrl:]]*) needs_deploy=true ;;
      README.md|Roadmap.md|Roadmap-archive.md|AssumptionLog.md|AGENTS.md|AGENT_ONBOARDING.md|CLAUDE.md|PRD/*.md|docs/*.md) ;;
      .github/workflows/test.yml|.github/workflows/docs.yml|.github/workflows/shellcheck.yml|.github/workflows/test-real.yml|.github/workflows/nightly.yml) ;;
      scripts/ci_scope.py|scripts/check_roadmap_structure.py|scripts/offline_gate_manifest.py) ;;
      scripts/ci_test_impact.py|scripts/test_impact_map.json|scripts/split_default_gate.py|scripts/run_split_default_suite.py) ;;
      scripts/nightly_regression.py|scripts/real_group_gate.py|scripts/prepare_real_test_auth.py) ;;
      scripts/run_fast_test_suite.py|scripts/run_default_test_suite.py|scripts/run_isolated_test_suite.py|scripts/run_opt_in_real_test_suite.py) ;;
      scripts/default_node_inventory.json|scripts/postgres_node_inventory.json|scripts/real_group_manifest.json|scripts/offline_integration_files.json) ;;
      .github/workflows/deploy-prod.yml|scripts/deploy_scope_check.sh|.cursor/rules/agent-workflow.mdc|scripts/train_handoff.py|scripts/train_handoff_core.py)
        if [[ "$approved_bootstrap" != true ]]; then needs_deploy=true; fi
        ;;
      tests/test_*.py)
        if [[ "${path#tests/}" == */* ]]; then needs_deploy=true; fi
        ;;
      *) needs_deploy=true ;;
    esac
  done

  if [[ ( "$seen_any" == false && "$allow_empty" == false ) || -n "$path" ]]; then
    needs_deploy=true
  fi

  echo "${needs_deploy}"
}

diff_paths() {
  git --no-replace-objects diff --name-only -z --no-renames --no-ext-diff \
    --ignore-submodules=none "$1" "$2" --
}

if (( $# != 4 )) || [[ "$1" != "--bootstrap" || ! "$2" =~ ^[0-9a-f]{40}$ ||
    ! "$3" =~ ^[0-9a-f]{40}$ || "$4" != "$2:"* ]]; then
  classify_paths false false
  exit
fi

approved="${4#*:}"
if [[ ! "$approved" =~ ^[0-9a-f]{40}$ ]] ||
   ! checkout="$(git --no-replace-objects rev-parse --verify HEAD)" || [[ "$checkout" != "$3" ]] ||
   ! transition="$(git --no-replace-objects rev-parse --verify "${approved}^{commit}")" || [[ "$transition" != "$approved" ]] ||
   ! git --no-replace-objects merge-base --is-ancestor "$2" "$approved" ||
   ! git --no-replace-objects merge-base --is-ancestor "$approved" "$3"; then
  classify_paths false false
  exit
fi

if cumulative="$(classify_paths true false)" && [[ "$cumulative" == false ]] &&
   prefix="$(diff_paths "$2" "$approved" | classify_paths true true)" && [[ "$prefix" == false ]] &&
   suffix="$(diff_paths "$approved" "$3" | classify_paths false true)" && [[ "$suffix" == false ]]; then
  echo false
else
  echo true
fi
