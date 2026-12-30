# Running the good trace on another machine

`good.csv` is the trace of the comparison: one worker, 20 minutes, 23,034 requests. **Do not edit it.**

```bash
sha256sum benchmarks/traces/good.csv     # must start with e56b36e0e1e4
```

All commands run in `~/herac`, unless they say otherwise. "Old machine" is where everything already works.

| Step | What | Where |
|---|---|---|
| 1 | [Check the machine](#1-check-the-machine) | new |
| 2 | [Clone](#2-clone) | new |
| 3 | [Build](#3-build) the programs and apps, or [copy them](#copy-everything-instead-of-building) | new |
| 4 | [Prepare the system](#4-prepare-the-system) | new |
| 5 | [Test one app](#5-test-before-the-trace) | new |
| 6 | [Run the trace](#6-run-the-trace) | new |
| 7 | [Make the plots](#7-make-the-plots) | new |

## 1. Check the machine

```bash
lscpu | grep "Model name"; grep -o -m1 avx512f /proc/cpuinfo; free -g | sed -n 2p; df -h ~ /tmp
ls -l /dev/kvm; cat /sys/module/kvm_intel/parameters/ept; docker --version; ldd --version | head -1
which javac jar lsof jq curl wget rsync python3; python3 -c "import matplotlib, numpy"
```

| Needs | Why |
|---|---|
| Intel CPU with KVM and AVX-512 | `pool`, `park` and `detach` turn AVX-512 on (`lambda-manager/src/scripts/herac-mode.sh`) |
| about 62 GB of memory | Herac `stock` reached 26 GB |
| 60 GB free in the home folder, 8 GB in `/tmp` | the web server copies its files (6 GB) to `/tmp` |
| your user can use `/dev/kvm` and Docker | groups `kvm` and `docker` |
| `sudo` | only for step 4 and EPT |

## 2. Clone

```bash
git clone --recurse-submodules -b herac-detach git@github.com:simaosanguinho/herac.git ~/herac
```

## 3. Build

On the new machine, in `~/herac`. First install Rust (https://rustup.rs), `cargo install just`, npm, zip, unzip, jq and
[`func`](https://github.com/knative/func/releases) v0.51.0.

### 3.1 Tools and apps

```bash
./setup.sh                                          # y only to "lambda manager", n to all others
source env.sh                                       # in every new terminal
bash benchmarks/traces/prepare-graalvm.sh           # Python and JavaScript for the Hydra apps

# Hydra, Knative and OpenWhisk apps. Questions: y y y n y n, and at the end y y y
BENCHMARK_BUILD_MODE=container ./build_examples.sh

# Two Hydra apps are installed as .zip, but the trace asks for the .so inside
(cd benchmarks/data/apps && unzip -o hy-jv-classify.zip && unzip -o hy-js-thumbnail.zip)

# Herac apps: for stock, and then the same ones for pool, park and detach
(cd benchmarks/src/hyperlight-wasm && just build)
bash benchmarks/src/hyperlight-wasm/build-aots-wt47.sh
```

Two messages of `build_examples.sh` are normal: "Please set PYTHON_HOME first" (the OpenWhisk Python apps were already
built in a container before it) and a failure of `python/hy-classify` (the trace does not use it).

### 3.2 Herac pool, park and detach

```bash
cargo build --release --manifest-path herac/Cargo.toml --target-dir herac/target-detach
mkdir -p herac/build && cp herac/target-detach/release/herac herac/build/herac-detach
```

### 3.3 Herac stock and Hydra's image: copy them

These are the same programs as in the earlier results. On the **old** machine, in `~/herac`:

```bash
NEW=user@new-machine          # change this
scp herac/build/herac-stock "$NEW:herac/herac/build/"          # needs glibc 2.35 or newer (Ubuntu 22.04)
docker save hydra:latest | gzip -1 | ssh "$NEW" 'gunzip | docker load'
```

To build them instead, see [the end](#build-stock-and-hydra).

`run_all.sh` builds the lambda manager and the trace tools in every run.

### 3.4 S3 inputs

`start-minio.sh` checks their MD5, so a wrong file is found before the run.

```bash
cd benchmarks/data
cp ../webserver/bacillus_subtilis.fasta .
wget -O 1.4.0.zip https://github.com/STEllAR-GROUP/hpx/archive/refs/tags/1.4.0.zip
python3 - <<'PY'
# 10 MiB of copies of video.mp4, copy k XORed with k
src, out, k = open("video.mp4", "rb").read(), bytearray(), 0
while len(out) < 10 << 20:
    out += bytes(b ^ (k & 0xFF) for b in src)
    k += 1
open("video_x10m.mp4", "wb").write(out[:10 << 20])
PY
cd ../..
```

### 3.5 Check that everything is there

```bash
ls -l herac/build/herac-stock herac/build/herac-detach
ls tmp/apps-wt47/*.aot | wc -l                                       # 15
ls benchmarks/data/apps/*.aot | wc -l                                # 15
ls benchmarks/data/apps/hy-*.so | wc -l                              # 23
docker images | grep -cE '^knative-'                                 # 23
ls benchmarks/src/*/cr-*/init.json | wc -l                           # 23 or more
docker images hydra:latest
```

## 4. Prepare the system

```bash
# Docker network of the containers. The apps, MinIO and the web server use the address 172.18.0.1.
ip -4 -br addr | grep 172.18.0.1
docker network create --subnet 172.18.0.0/16 --gateway 172.18.0.1 argo    # if the line above printed nothing
docker network create argo                                                # if it printed an address

# Herac runs as a service of your user: keep it alive after you log out
loginctl enable-linger

# The folder for the memory of detach, on a disk and not in /tmp
mkdir -p ~/xhl-tier

# Until the next restart. The first is needed by detach, the second is how the old machine is set.
echo 1 | sudo tee /proc/sys/vm/unprivileged_userfaultfd
echo 1 | sudo tee /sys/kernel/rcu_expedited
```

After all runs, set `unprivileged_userfaultfd` back to 0.

## 5. Test before the trace

```bash
source env.sh
bash lambda-manager/build.sh
bash benchmarks/webserver/start.sh
bash benchmarks/minio/start-minio.sh

cd lambda-manager/tests
HERAC_MODE=pool ./herac-manual.sh start && ./herac-manual.sh run all; ./herac-manual.sh stop
./hydra-manual.sh start && ./hydra-manual.sh run all; ./hydra-manual.sh stop
./knative-manual.sh start && ./knative-manual.sh run all; ./knative-manual.sh stop
./openwhisk-manual.sh start && ./openwhisk-manual.sh run all; ./openwhisk-manual.sh stop
cd ../..
```

## 6. Run the trace

Each runtime takes a bit more than 20 minutes. **Do not run anything else at the same time.** `run_all.sh`
restarts the web server and MinIO, runs the runtimes whose flag is 1, one after the other, and stops
containers named `lambda_*` and anything on ports 30008 and 30009.

```bash
source env.sh
export TRACE_FILE=$PWD/benchmarks/traces/good.csv
export RESULTS_ROOT=$HOME/herac-results/runs/good_run1     # a new folder for each comparison

# Turns on only the given flags of run_all.sh
function only {
    sed -i -E 's/^(RUN_[A-Z_]+)=.*/\1=0/' run_all.sh
    for flag in "$@"; do sed -i "s/^$flag=.*/$flag=1/" run_all.sh; done
    grep '^RUN_' run_all.sh
}
```

**With EPT on:** Herac `stock`, Hydra, Knative and OpenWhisk.

```bash
sudo modprobe -r kvm_intel && sudo modprobe kvm_intel ept=1
cat /sys/module/kvm_intel/parameters/ept          # Y
only RUN_HE RUN_HY_DC RUN_KN RUN_OW
./run_all.sh 2>&1 | tee run_ept_on.log
```

**With EPT off:** Herac `pool`, `park` and `detach`.

```bash
sudo modprobe -r kvm_intel && sudo modprobe kvm_intel ept=0
cat /sys/module/kvm_intel/parameters/ept          # N
only RUN_HE_POOL RUN_HE_PARK RUN_HE_DETACH
./run_all.sh 2>&1 | tee run_ept_off.log
```

`modprobe -r` fails while a virtual machine runs. EPT changes for every virtual machine on the computer, so
ask first if it is shared.

| Flag | Runs | Results in `$RESULTS_ROOT` |
|---|---|---|
| `RUN_HE` | Herac `stock` | `he/` |
| `RUN_HE_POOL`, `RUN_HE_PARK`, `RUN_HE_DETACH` | the other Herac modes | `he-pool/`, `he-park/`, `he-detach/` |
| `RUN_HY_DC` | Hydra | `hy/` |
| `RUN_KN` | Knative | `kn/` |
| `RUN_OW` | OpenWhisk | `ow/` |

Check each run:

```bash
head -4 $RESULTS_ROOT/*/settings.txt      # the trace must be e56b36e0e1e4, with 23034 requests
grep -H EPT $RESULTS_ROOT/*/settings.txt
```

Do not mix runs of two machines in one plot.

## 7. Make the plots

```bash
cd benchmarks/results/experiment/azure-replay
python3 azure-replay-density-runs.py $RESULTS_ROOT --out $RESULTS_ROOT/density
python3 azure-replay-latency-runs.py $RESULTS_ROOT --out $RESULTS_ROOT/latency
```

## Copy everything instead of building

Then the new machine runs exactly the same programs. It needs glibc 2.35 or newer (Ubuntu 22.04). Do step 2,
this, and then step 4.

On the **old** machine:

```bash
cd ~/herac
NEW=user@new-machine          # change this

# Java, Herac, the compiled apps and the inputs (about 9 GB)
rsync -avR env.sh resources/graalvm-jdk-17.0.7+8.1 herac/build/herac-stock herac/build/herac-detach \
    tmp/apps tmp/apps-wt47 benchmarks/data benchmarks/webserver/ffmpeg "$NEW:herac/"

# OpenWhisk apps (1.3 GB, only to run OpenWhisk)
rsync -avR benchmarks/src/*/cr-*/init.json "$NEW:herac/"

# Docker images: Hydra and the 23 Knative apps
docker save hydra:latest $(docker images --format '{{.Repository}}:{{.Tag}}' | grep '^knative-.*:latest$') \
    | gzip -1 | ssh "$NEW" 'gunzip | docker load'

# OpenWhisk images (only to run OpenWhisk)
docker save openwhisk/java8action openwhisk/action-python-v3.9 openwhisk/action-nodejs-v12 \
    | gzip -1 | ssh "$NEW" 'gunzip | docker load'
```

The S3 keys are not copied: `start-minio.sh` makes new ones and loads the inputs from `benchmarks/data`.

On the **new** machine, use the copied Herac instead of building it:

```bash
sed -i 's/^REBUILD_HERAC_RUNTIME=.*/REBUILD_HERAC_RUNTIME=0/' run_all.sh
```

## Build stock and Hydra

Only if you cannot copy them.

```bash
# Herac stock: the original Herac, from the branch herac-integration. That branch has no Cargo.lock: without the next
# line, Cargo takes libraries that need a newer Rust, and the build fails
export CARGO_RESOLVER_INCOMPATIBLE_RUST_VERSIONS=fallback
git worktree add ~/herac-stock-src origin/herac-integration
git -C ~/herac-stock-src submodule update --init hyperlight-wasm
cargo build --release --manifest-path ~/herac-stock-src/herac/Cargo.toml
cp ~/herac-stock-src/herac/target/release/herac herac/build/herac-stock
```

```bash
# Hydra. Two changes to its Dockerfile first: remove a MinIO tool that cannot be downloaded any more (the trace does not
# use it), and add two libraries for the thumbnail app
sed -i '/^# Detect the processor architecture/,/mv mc/d' images/hydra/Dockerfile
sed -i 's/install libopenjp2-7-dev/install libopenjp2-7-dev libjpeg62-turbo libfreetype6/' images/hydra/Dockerfile

bash builder/build.sh                                    # the image argo-builder, if build_examples.sh did not make it
bash benchmarks/traces/prepare-graalvm.sh --venv         # Hydra's Python packages, about 15 minutes
bash hydra/build.sh                                      # the program, in the image argo-builder
bash images/hydra/build_container_image.sh               # the image hydra:latest: y y
```
