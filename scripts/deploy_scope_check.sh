#!/usr/bin/env bash
set -euo pipefail

seen_any=false
needs_deploy=false
path=""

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
    tests/test_*.py)
      if [[ "${path#tests/}" == */* ]]; then needs_deploy=true; fi
      ;;
    *) needs_deploy=true ;;
  esac
done

if [ "${seen_any}" = false ] || [ -n "${path}" ]; then
  needs_deploy=true
fi

echo "${needs_deploy}"
