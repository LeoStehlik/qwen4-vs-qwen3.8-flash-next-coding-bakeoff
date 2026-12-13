#!/usr/bin/env bash
# Replay the archived clipboard implementations with the same runtime and type assertions.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
upstream=$(cd "${1:?usage: replay.sh /path/to/wrenlore-with-installed-dependencies}" && pwd)
node_image=${NODE_IMAGE:-node:24.22.1-bookworm-slim}
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
base=32a905e16907fd1638a95ea70336e453cd365eca
shipped=3f6044b78dbd7b60fd7329c4d568ec4ac58d9e34
files=(packages/editor-ext/src/lib/utils.ts apps/client/src/hooks/use-clipboard.ts)
test -d "$upstream/node_modules/.pnpm" || { echo "Install the WrenLore pnpm dependencies first" >&2; exit 1; }
for arm in baseline candidate q8 bf16 shipped; do
  revision=$base
  if [[ $arm == shipped ]]; then revision=$shipped; fi
  dest="$scratch/$arm"
  mkdir -p "$dest"
  git -C "$upstream" archive "$revision" -- "${files[@]}" | tar -xf - -C "$dest"
  if [[ $arm == candidate ]]; then (cd "$dest" && git apply "$repo/patches/titus-t2/clipboard.patch"); fi
  if [[ $arm == q8 ]]; then (cd "$dest" && git apply "$repo/patches/qwen4-vulkan-q8/clipboard.patch"); fi
  if [[ $arm == bf16 ]]; then (cd "$dest" && git apply "$repo/patches/qwen4-vulkan-q8/clipboard-bf16-ple.patch"); fi
  options=(--rm --network none --cap-drop ALL --security-opt no-new-privileges
    --user "$(id -u):$(id -g)" -v "$dest:/work:ro" -v "$repo/tasks/clipboard/judge:/judge:ro"
    -v "$upstream/node_modules:/deps/node_modules:ro" -w /work
    -e NODE_PATH=/deps/node_modules:/deps/node_modules/.pnpm/node_modules)
  if [[ -n ${NODE_BINARY:-} ]]; then options+=(-v "$NODE_BINARY:/usr/local/bin/node:ro"); fi
  case $arm in
    baseline) passed=6; type_rc=1 ;;
    candidate) passed=11; type_rc=1 ;;
    q8|bf16) passed=12; type_rc=1 ;;
    shipped) passed=13; type_rc=0 ;;
  esac
  output="$scratch/$arm-runtime.log"
  actual=0
  docker run "${options[@]}" "$node_image" node --require /judge/register.cjs --test --test-reporter=tap /judge/grade.cjs > "$output" 2>&1 || actual=$?
  if ! grep -Fxq "# pass $passed" "$output" || ! grep -Fxq '# tests 13' "$output" ||
     ! grep -Fxq "# fail $((13 - passed))" "$output" || (( actual != (passed < 13) )); then cat "$output"; exit 1; fi
  actual=0
  docker run "${options[@]}" "$node_image" node /judge/types.cjs > "$scratch/$arm-types.log" 2>&1 || actual=$?
  if ((actual != type_rc)); then cat "$scratch/$arm-types.log"; exit 1; fi
  if [[ $arm == baseline ]]; then grep -Fq "'onError' does not exist" "$scratch/$arm-types.log"; fi
  if [[ $arm == q8 || $arm == bf16 ]]; then
    grep -Eq '^not ok [0-9]+ - fallback reports refusal and removes its temporary field' "$output"
  fi
  if [[ $arm == candidate || $arm == q8 || $arm == bf16 ]]; then grep -Fq "Type 'boolean' is not assignable to type 'void'" "$scratch/$arm-types.log"; fi
  echo "$arm: $passed/13 runtime checks passed, TypeScript exit $actual"
done
