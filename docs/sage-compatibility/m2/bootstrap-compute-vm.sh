#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly script_dir
readonly persistent_root="${SAGEJS_M2_PERSISTENT_ROOT:-/home/user}"
readonly node_version="26.5.1"
readonly pnpm_version="11.9.0"
readonly micromamba_version="2.9.0"
readonly sage_version="10.9"
readonly sage_commit="686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
readonly node_archive="node-v${node_version}-linux-x64.tar.xz"
readonly node_url="https://nodejs.org/dist/v${node_version}"
readonly sage_lock="${script_dir}/sage-10.9-linux-64.explicit"

if [[ ! -d "${persistent_root}" ]]; then
  echo "persistent root does not exist: ${persistent_root}" >&2
  exit 1
fi

if [[ "$(uname -s)" != "Linux" || "$(uname -m)" != "x86_64" ]]; then
  echo "M2 compute bootstrap requires Linux x86-64" >&2
  exit 1
fi

mkdir -p \
  "${persistent_root}/artifacts" \
  "${persistent_root}/build/native-cache" \
  "${persistent_root}/ccache" \
  "${persistent_root}/opt" \
  "${persistent_root}/repos" \
  "${persistent_root}/tmp" \
  "${persistent_root}/worktrees" \
  "${persistent_root}/.cache/micromamba" \
  "${persistent_root}/.local/bin" \
  "${persistent_root}/.local/share/pnpm/store"

sudo env DEBIAN_FRONTEND=noninteractive apt-get update
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  autoconf automake bison build-essential ca-certificates ccache clang cmake \
  curl flex gfortran git-lfs jq libbz2-dev libffi-dev libgmp-dev liblapack-dev \
  liblzma-dev libmpc-dev libmpfr-dev libncurses-dev libopenblas-dev \
  libreadline-dev libsqlite3-dev libssl-dev libtool libzmq3-dev libzstd-dev \
  lld m4 ninja-build patch patchelf pkg-config python3-dev python3-venv rsync \
  unzip xz-utils zip zstd
sudo apt-get clean

cd "${persistent_root}/opt"
if [[ ! -x "${persistent_root}/opt/node-v${node_version}-linux-x64/bin/node" ]]; then
  curl -fL --retry 3 -O "${node_url}/${node_archive}"
  curl -fL --retry 3 -O "${node_url}/SHASUMS256.txt"
  grep " ${node_archive}$" SHASUMS256.txt | sha256sum -c -
  tar -xJf "${node_archive}"
fi
ln -sfn "${persistent_root}/opt/node-v${node_version}-linux-x64" \
  "${persistent_root}/opt/node"
sudo ln -sfn "${persistent_root}/opt/node/bin/node" /usr/local/bin/node
sudo ln -sfn "${persistent_root}/opt/node/bin/npm" /usr/local/bin/npm
sudo ln -sfn "${persistent_root}/opt/node/bin/npx" /usr/local/bin/npx

if [[ ! -x "${persistent_root}/.local/bin/pnpm" ]] || \
   [[ "$("${persistent_root}/.local/bin/pnpm" --version)" != "${pnpm_version}" ]]; then
  npm install --global --prefix "${persistent_root}/.local" "pnpm@${pnpm_version}"
fi
sudo ln -sfn "${persistent_root}/.local/bin/pnpm" /usr/local/bin/pnpm

mkdir -p "${persistent_root}/opt/micromamba"
if [[ ! -x "${persistent_root}/opt/micromamba/micromamba" ]]; then
  curl -Ls --retry 3 \
    "https://micro.mamba.pm/api/micromamba/linux-64/${micromamba_version}" |
    tar -xj -C "${persistent_root}/opt/micromamba" \
      --strip-components=1 bin/micromamba
fi

export MAMBA_ROOT_PREFIX="${persistent_root}/.cache/micromamba"
if [[ ! -x "${persistent_root}/opt/sage-${sage_version}/bin/sage" ]]; then
  if [[ ! -f "${sage_lock}" ]]; then
    echo "missing pinned Sage environment lock: ${sage_lock}" >&2
    exit 1
  fi
  "${persistent_root}/opt/micromamba/micromamba" create -y \
    -p "${persistent_root}/opt/sage-${sage_version}" \
    --file "${sage_lock}"
fi

if [[ ! -d "${persistent_root}/repos/sage-${sage_version}/.git" ]]; then
  git clone --filter=blob:none --no-checkout \
    https://github.com/sagemath/sage.git \
    "${persistent_root}/repos/sage-${sage_version}"
fi
git -C "${persistent_root}/repos/sage-${sage_version}" fetch \
  --filter=blob:none origin "${sage_commit}"
git -C "${persistent_root}/repos/sage-${sage_version}" checkout \
  --detach "${sage_commit}"

test "$(git -C "${persistent_root}/repos/sage-${sage_version}" rev-parse HEAD)" = \
  "${sage_commit}"
test "$(node --version)" = "v${node_version}"
test "$(pnpm --version)" = "${pnpm_version}"
test "$("${persistent_root}/opt/sage-${sage_version}/bin/sage" --version)" = \
  "${sage_version}"

printf '%s\n' \
  "M2 compute bootstrap complete" \
  "Node: $(node --version)" \
  "pnpm: $(pnpm --version)" \
  "Sage: $("${persistent_root}/opt/sage-${sage_version}/bin/sage" --version)" \
  "Sage source: ${sage_commit}"
