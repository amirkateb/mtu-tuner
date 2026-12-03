<div align="center">

# Smart MTU Auto Tuner

**Linux MTU discovery, diagnostics and reversible network tuning**

[![Version](https://img.shields.io/badge/version-2.0.0-blue)](https://github.com/amirkateb/mtu-tuner)
![Platform](https://img.shields.io/badge/platform-Linux-orange)
![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB)
![Netplan](https://img.shields.io/badge/Netplan-optional-success)

**by [amirkateb](https://github.com/amirkateb)**

[Installation](#installation) · [Usage](#discovery-and-diagnostics) · [Safe changes](#safe-network-changes) · [Verification](#verification) · [راهنمای فارسی](#persian)

</div>

Netplan is **not** required. A modular Python 3.9+ standard-library implementation is launched through Bash; no pip packages or Docker are required. The interactive terminal has 24 tools and critical operations also have a CLI. The local installer does not fetch dependencies, restart networking or apply an MTU change.

## Installation

### 1. Install prerequisites

Linux with Bash, Python 3.9+, iproute2, iputils ping and flock is required. Install Git for the clone method, or curl and tar for the archive method. Administrative access is required for system-wide installation and network changes, not necessarily for discovery. If logged in as root, omit `sudo` (or install it on systems without it).

**Debian / Ubuntu**

```bash
sudo apt update
sudo apt install -y git bash python3 iproute2 iputils-ping util-linux
```

**RHEL / Rocky / AlmaLinux / Fedora**

```bash
sudo dnf install -y git bash python3 iproute iputils util-linux
```

**Alpine Linux (as root)**

```sh
apk add git bash python3 iproute2 iputils util-linux coreutils
```

**Arch Linux** (use the normal full-system upgrade procedure to avoid partial upgrades)

```bash
sudo pacman -Syu --needed git bash python iproute2 iputils util-linux
```

| Optional tool | Purpose |
|---|---|
| `tracepath` (Debian/Ubuntu: `iputils-tracepath`) | Complementary path diagnostics |
| `iperf3` | Authorized throughput tests |
| `curl` | HTTP benchmarks / archive downloads |
| `nftables` | Explicit MSS clamping operations |
| `systemd-run` | Independent rollback watchdog for SSH changes |

Package names and Python versions vary with distribution release. Older systems may need a supported newer Python; check `python3 --version`. Use the iputils implementation of ping, not a BusyBox ping with incomplete DF options. Netplan is only needed if selecting its persistent backend.

### 2. Install directly from GitHub (recommended)

Run from a writable directory that does not already contain a folder named `mtu-tuner`:

```bash
git clone --depth 1 https://github.com/amirkateb/mtu-tuner.git
cd mtu-tuner
bash ./mtu-tuner doctor
# Inspect the downloaded source and installer before running as root.
sudo bash install.sh
```

Quick command (after installing dependencies and trusting the source):

```bash
git clone --depth 1 https://github.com/amirkateb/mtu-tuner.git && cd mtu-tuner && sudo bash install.sh
```

The `main` branch is mutable. For a reproducible installation, clone the repository and check out an independently verified commit or tag before running the installer. Do not pipe remote code directly into a root shell.

### 3. Install without Git (GitHub source archive)

Install `curl`, `tar` and the runtime prerequisites first. For example, on Debian/Ubuntu:

```bash
sudo apt install -y curl tar ca-certificates bash python3 iproute2 iputils-ping util-linux
```

Download and extract as an ordinary user, inspect the files, then install:

```bash
workdir=$(mktemp -d)
curl -fL --retry 3 https://github.com/amirkateb/mtu-tuner/archive/refs/heads/main.tar.gz -o "$workdir/source.tar.gz" &&
tar -xzf "$workdir/source.tar.gz" -C "$workdir" &&
cd "$workdir/mtu-tuner-main"
```

Only proceed after the download/extraction succeeds and after inspecting the source:

```bash
sudo bash install.sh
```

The archive contains the full project. Downloading only `install.sh` or `mtu-tuner.sh` is insufficient because both depend on sibling files. The archive is from the current `main` branch, not necessarily a tagged release.

### 4. Verify and launch

```bash
command -v mtu-tuner
mtu-tuner --version
mtu-tuner doctor
mtu-tuner status
mtu-tuner discover --target 1.1.1.1 --mode balanced --save
sudo mtu-tuner
```

The installer creates:

| Location | Purpose |
|---|---|
| `/usr/local/bin/mtu-tuner` | Command (symbolic link) |
| `/usr/local/lib/mtu-tuner/` | Installed code, examples and documentation |
| `/var/lib/mtu-tuner/` | Protected root state, history and transaction journals |

If discovery requires elevated ping privileges, rerun it with `sudo`. Discovery alone does not change MTU. Use `--dry-run` before changing anything, especially on an SSH-only VPS.

### Run without system-wide installation

From the cloned or extracted project directory:

```bash
bash ./mtu-tuner doctor
bash ./mtu-tuner discover --target 1.1.1.1 --mode balanced
sudo bash ./mtu-tuner
```

If you have the original distribution ZIP instead:

```bash
unzip smart-mtu-auto-tuner-v2.0.0.zip
cd mtu-tuner-2.0.0
bash ./mtu-tuner doctor
sudo bash install.sh
```

`bash mtu-tuner.sh` also works from the source directory. Keep `launch.py` and the `mtutuner/` package beside the launcher.

## Upgrade and maintenance

### Update an existing version 2 installation

From the original Git clone (replace the example path):

```bash
cd ~/mtu-tuner
git status --short
git pull --ff-only
# Review the incoming source before reinstalling.
sudo bash install.sh
mtu-tuner --version
mtu-tuner doctor
```

If you installed from an archive or removed the original clone, repeat the GitHub installation in a fresh directory. Merely running `git pull` does not update the installed copy. Stop any running monitor or active mutation before upgrading. The installer preserves state and refuses to replace the application while unresolved transactions exist. Use `sudo mtu-tuner history` and `sudo mtu-tuner rollback TRANSACTION_ID` to resolve transactions as appropriate; investigate any rollback failure before retrying. Do not delete journals to bypass this check. Restart separately installed monitor services only if needed.

### Migrate from the legacy single-file version 1

Version 2 refuses to overwrite an unrelated `/usr/local/bin/mtu-tuner`. If you installed v1 using the old standalone script, inspect the existing command first:

```bash
command -v mtu-tuner
ls -l /usr/local/bin/mtu-tuner
file /usr/local/bin/mtu-tuner
```

Only if you confirm it is your old standalone v1 file (not an unrelated program or the managed v2 symbolic link), move it to a unique backup name:

```bash
sudo mv -i /usr/local/bin/mtu-tuner "/usr/local/bin/mtu-tuner.v1-backup.$(date +%Y%m%d-%H%M%S)"
```

Then run `sudo bash install.sh` from the v2 source directory. Existing v1 Netplan overrides and other previously applied settings are **not** automatically migrated or removed; inspect them separately. Do not reset the network just to install the new program.

### Uninstall

If you installed a monitor service separately, stop/disable it first. Inspect history and roll back committed changes newest-first if you want to restore the prior network settings:

```bash
sudo mtu-tuner history
# Replace TRANSACTION_ID with the actual ID; repeat as required.
sudo mtu-tuner rollback TRANSACTION_ID
sudo bash /usr/local/lib/mtu-tuner/uninstall.sh
```

To remove the software but intentionally retain committed network changes:

```bash
sudo bash /usr/local/lib/mtu-tuner/uninstall.sh --keep-changes
```

Unresolved transactions still block removal. The uninstaller preserves `/var/lib/mtu-tuner/` and does not erase backups or history. Keep state private. A manually installed monitor service must be removed separately.

### Troubleshooting installation

| Error / symptom | Action |
|---|---|
| `Missing python3`, `ip`, `ping` or `flock` | Install the missing prerequisites above and rerun the installer. |
| Python version too old | Use Python 3.9+ available as `python3`. |
| `Existing unrelated /usr/local/bin/mtu-tuner` | Inspect the command; migrate only a confirmed legacy v1 installation. |
| `Existing unmanaged install directory` | Inspect the directory and its ownership; do not overwrite unknown files. |
| `Unresolved transaction` | Inspect history and safely resolve the transaction; do not erase state. |
| `destination path ... already exists` | Use the original clone or clone into a new directory. |
| `mtu-tuner: command not found` | Check `ls -l /usr/local/bin/mtu-tuner` and your PATH; try `/usr/local/bin/mtu-tuner --version`. |
| Netplan is missing | No action needed for discovery or runtime tuning; use an appropriate supported persistent backend if required. |
| SSH change refused | Use a working systemd watchdog or out-of-band console; do not bypass the safety check. |

## Discovery and diagnostics

```sh
mtu-tuner discover --target example.com --family 4 --mode quick
mtu-tuner discover --target 1.1.1.1 --target 8.8.8.8 --gateway --jobs 2 --format json
mtu-tuner discover --targets 1.1.1.1,8.8.8.8 --mode deep --tracepath --save
mtu-tuner discover --target 2606:4700:4700::1111 --family 6
mtu-tuner discover --target 1.1.1.1 --interface ens3 --count 5 --timeout 2 --max-time 180
mtu-tuner blackhole --target 1.1.1.1 --tracepath
mtu-tuner diagnose --target example.com --port 443 --format html > diagnostic.html
mtu-tuner --settings examples/settings.json discover --target 1.1.1.1
mtu-tuner interfaces --format json
mtu-tuner routes --format json
```

Profiles: quick (2 probes per search step, 5 final); balanced (3, 10); deep (5, 30). Strict all-packet success is deliberate; packet loss is not treated as proof of a path MTU boundary. `--count` sets search repetitions; profiles control final verification. `--max-time` limits the ICMP search per address, not DNS lookup or optional tracepath. `--minimum`, `--maximum`, `--interval`, `--method auto|do|probe`, `--family`, `--jobs`, `--quiet` are supported. Output: text, JSON, CSV, HTML; monitoring JSON is JSONL. DNS resolves up to 8 addresses per name (maximum 32 overall). Public DNS IPs are optional fallback targets, not proof of global connectivity. Use `--target` for your service or tunnel endpoint.

- **HIGH / VERIFIED_BOUNDARY**: final successful size plus explicit fragmentation/PTB at next size, with no ambiguous search steps.
- **MEDIUM / VERIFIED_AT_CEILING**: final successful size at the local or requested ceiling; larger packets were not tested.
- **LOW / BLACK_HOLE_SUSPECTED / INCONCLUSIVE_BOUNDARY**: repeatable failure or loss around the boundary, but no strong proof. Never auto-apply.
- **NONE**: baseline, final verification, permissions, local limit, or search budget failed; no recommendation.

A successful round-trip ICMP exchange is evidence for that flow; not a guarantee of directional PMTU, TCP/UDP behavior, ECMP, all destinations, or performance. Tracepath and TCP can use other flows. The tool does not silently lower the interface for a discovery result. The smallest measured path is not a universal interface MTU.

## Safe network changes

**Use a console or out-of-band access for the first test.** Inspect the plan first. `--yes` explicitly authorizes committing after checks; interactive mode asks for `YES`. An independent rollback watchdog is armed before mutation. On SSH, a working systemd-run watchdog is required, and automatic commit additionally requires a successful control probe for interface changes. Other SSH mutation modes require interactive confirmation. On a local non-systemd console, a detached watchdog is used. It cannot protect against power loss, kernel panic, a killed watchdog, or systems that kill all session processes. Persistent journals support manual recovery. Never assume SSH safety is absolute.

```sh
# Preview only (no mutation)
sudo mtu-tuner apply --target 1.1.1.1 --interface ens3 --mtu 1420 --temporary --dry-run
# Test temporarily with independent rollback and confirmation
sudo mtu-tuner apply --target 1.1.1.1 --interface ens3 --mtu 1420 --temporary --rollback-timeout 90
# Auto-discover then explicitly choose to commit an interface change
sudo mtu-tuner apply --target 1.1.1.1 --interface ens3
# Probe above current MTU, if driver supports it; always restores old MTU
sudo mtu-tuner probe-higher --target 1.1.1.1 --interface ens3 --mtu 1500 --rollback-timeout 120
# Prefer a scoped route for a single destination (never overwrites existing routes)
sudo mtu-tuner route --target 203.0.113.10 --mtu 1420 --mss 1380 --dry-run
sudo mtu-tuner route --target 203.0.113.10 --mtu 1420 --mss 1380
# Example subnet: only use if the whole subnet shares the same ordinary route
sudo mtu-tuner route --target 203.0.113.10 --prefix 203.0.113.0/24 --mtu 1420
sudo mtu-tuner history
sudo mtu-tuner rollback TRANSACTION_ID
```

Transactions snapshot the intended state, journal each step before writing, refuse simultaneous unresolved transactions in the same namespace, verify readback, verify destination reachability, and reverse started steps on failure or timeout. Rollback refuses to overwrite external changes and reports `rollback_failed`. Restore the newest changes first. `--allow-virtual` is needed for potentially managed virtual interfaces; this is not a recommendation to change Docker/CNI/bridge interfaces. Loopback changes are rejected. IPv6 interfaces with addresses cannot be set below 1280. Runtime route changes are intentionally temporary and restricted to simple main-table unicast routing; complex FIB/ECMP/policy routing is refused. No default route is replaced. Route MSS sets `advmss` (not a universal clamp).

### Persistent configuration, without assuming Netplan

```sh
sudo mtu-tuner apply --target 1.1.1.1 --mtu 1420 --persistent --backend auto --dry-run
sudo mtu-tuner apply --target 1.1.1.1 --mtu 1420 --persistent --backend networkmanager
# Explicit ID/category when needed
sudo mtu-tuner apply --target 1.1.1.1 --mtu 1420 --persistent --backend netplan --netplan-id ens3 --netplan-kind ethernets
```

| Backend | Strategy / restrictions |
|---|---|
| Netplan | Dedicated per-interface YAML override and `netplan generate`; only unambiguous ID association, no `netplan apply` or network restart. |
| NetworkManager | Modify active connection UUID MTU property, read back; no connection reactivation. Unsupported profile types refused. |
| systemd-networkd | Dedicated `.network.d/90-mtu-tuner.conf`, only exact single-interface `[Match] Name=` configuration. |
| ifupdown | Per-interface executable hook (including Debian/Alpine if ifquery confirms the interface). |
| WireGuard | Explicit canonical `/etc/wireguard/IFACE.conf`, update `[Interface] MTU`; refuse `SaveConfig=true`. |
| OpenVPN | Explicit `--backend openvpn --config /etc/openvpn/...conf`, config must name exact device; complex configs refused. |
| systemd fallback | Explicit `--backend systemd` only for ordinary physical interface on a running systemd host; oneshot after network-online. May be overridden by manager or later reconnect. |
| No supported manager | Temporary tuning, reporting and diagnostics still work. Permanent config is refused instead of guessing. |

Persistent mode sets and validates **runtime** link MTU, then stages native config for next activation. No blanket restart of networking occurs. Reboot/reconnect validation is the administrator's responsibility. Existing legacy Netplan overrides should be reviewed separately, since they may conflict. Native backend auto-detection is conservative; if ambiguous, use `--dry-run`, choose a verified backend manually, or edit natively. Restore after reboot reverses recorded persistent steps when the host namespace can be identified; it does not blindly restore stale runtime ifindex values. Recheck link state after reconnect.

## Advanced tools

```sh
mtu-tuner calc --outer 1500 --protocol wireguard4+gre4
mtu-tuner calc --outer 1500 --protocol custom --custom 96
sudo mtu-tuner tcp-probing --value 1 --dry-run
sudo mtu-tuner tcp-probing --value 1 --persistent
sudo mtu-tuner mss-clamp --interface wg0 --mss 1360 --dry-run
sudo mtu-tuner mss-clamp --interface wg0 --mss 1360
```

The calculator includes WireGuard, GRE, IPIP, SIT, PPPoE, VXLAN, Geneve and custom overhead, including additive layers. Values use base headers; encryption, padding, VLAN, GRE keys, extension headers and nested layer semantics may differ. Xray/VLESS/XHTTP/REALITY is not assigned a fictitious fixed overhead. Tune the underlying transport or actual TUN device. `tcp-probing` changes a global TCP kernel setting only on explicit request (0 disabled, 1 black-hole, 2 always); the nftables MSS clamp adds a separate temporary table and applies only to forwarded SYN/SYN-ACK traffic on the named interface, never increasing a smaller MSS. The user must verify policy and firewall behavior.

### Cooperating UDP and performance tests

Run a short-lived UDP responder only on your own test server and permit only the client address. Restrict its firewall separately. It validates protocol magic, limits packet size, rate and duration, and never amplifies payload. Use both commands on cooperating hosts:

```sh
# Server example (replace documentation addresses)
mtu-tuner udp-echo --bind 192.0.2.10 --allow 192.0.2.20 --duration 120
# Client
mtu-tuner udp-probe --target 192.0.2.10 --mtu 1420 --count 5
# Before and after authorized throughput tests (iperf3 -s on own test server)
mtu-tuner benchmark --target 192.0.2.10 --iperf --authorized --format json > before.json
# Apply a tested change separately, then repeat under the same conditions
mtu-tuner benchmark --target 192.0.2.10 --iperf --authorized --format json > after.json
mtu-tuner compare --before before.json --after after.json
# Optional bounded HTTP download from an authorized endpoint, no redirects
mtu-tuner benchmark --target 192.0.2.10 --url https://your-server.example/test.bin --authorized
```

UDP and TCP diagnostics are complementary, not a full implementation of RFC 8899/DPLPMTUD. `benchmark` reports ICMP RTT variation, loss, network counters, CPU load averages, optional throughput and HTTP metrics. It does not claim changes improve throughput; comparison needs repeated controlled runs. `iperf3` and `curl` are optional; no unauthorized public speed-test endpoint is automatically contacted.

### Monitoring and reporting

```sh
mtu-tuner monitor --target 1.1.1.1 --mtu 1420 --interval 30 --samples 10 --save
mtu-tuner monitor --target 1.1.1.1 --mtu 1420 --format json --webhook https://your-endpoint.example/mtu
# Telegram credentials via environment, not CLI arguments or reports
export MTU_TELEGRAM_BOT_TOKEN='123456:REPLACE_ME'
export MTU_TELEGRAM_CHAT_ID='123456'
mtu-tuner monitor --target 1.1.1.1 --mtu 1420 --telegram
mtu-tuner backup --format json > network-snapshot.json
mtu-tuner history --format json
```

Monitoring is read-only and sends opt-in alerts when route/interface MTU/probe status or reported PMTU hint changes. It samples a chosen packet size, rather than doing an expensive full discovery every interval. The service in `examples/` is opt-in; replace the test IP, review privileges and install manually. Root reports and transaction journals are under `/var/lib/mtu-tuner`; non-root reports use `$XDG_STATE_HOME/mtu-tuner` or `~/.local/state/mtu-tuner`. The root journal may contain sensitive VPN config snapshots; keep it private and do not upload it unredacted. `backup` creates a read-only inventory, not a general-purpose full-network restore image. `restore ID` aliases `rollback ID`.

CLI exit codes: 0 success, 1 operational/input error, 2 argument parsing error, 3 inconclusive discovery or UDP probe, 4 rollback failure, 130 interrupted. JSON results go to stdout; error/progress messages use stderr. Interactive output supports `NO_COLOR=1`.

## Verification

```sh
python3 -m unittest discover -s tests -v
bash tests/integration.sh
```

Integration creates isolated user/network/mount namespaces and temporary state; if your host disables unprivileged user namespaces or required capabilities, run only the unit tests or use a disposable Linux VM. See `docs/TEST-REPORT.md` for the actual tested scope and outstanding limitations. No claim is made that untested backends have been validated on every Linux distribution.

Further technical references: Linux `ip-route(8)`, `ping(8)`, RFC 1191 / 8201 / 8899; [Linux IP sysctl](https://docs.kernel.org/networking/ip-sysctl.html), [Netplan documentation](https://netplan.readthedocs.io/), [nftables header mangling](https://wiki.nftables.org/wiki-nftables/index.php/Mangling_packet_headers).


<a id="persian"></a>
## راهنمای فارسی نصب و استفاده

نسخه ۲ یک برنامه ماژولار برای تشخیص و عیب‌یابی MTU در لینوکس است. نصب Netplan، Docker و بسته‌های pip الزامی نیست. برای تنظیم دائمی، مدیر شبکه فعال باید پشتیبانی شود؛ در غیر این صورت تشخیص و تغییر موقت همچنان در دسترس است.

### نصب مستقیم روی Ubuntu و Debian

```bash
sudo apt update
sudo apt install -y git bash python3 iproute2 iputils-ping util-linux
git clone --depth 1 https://github.com/amirkateb/mtu-tuner.git
cd mtu-tuner
bash ./mtu-tuner doctor
sudo bash install.sh
```

پس از بررسی کد، نسخه کوتاه دستور نصب:

```bash
git clone --depth 1 https://github.com/amirkateb/mtu-tuner.git && cd mtu-tuner && sudo bash install.sh
```

اگر با کاربر root وارد شده‌اید، `sudo` را حذف کنید. برای سایر توزیع‌ها و نصب بدون Git، بخش [Installation](#installation) را ببینید. نسخه شاخه main ممکن است تغییر کند؛ برای نصب قابل تکرار از commit یا tag بررسی‌شده استفاده کنید. تنها دانلود فایل Bash کافی نیست.

### اجرا و بررسی اولیه

```bash
mtu-tuner --version
mtu-tuner doctor
mtu-tuner status
mtu-tuner discover --targets 1.1.1.1,8.8.8.8 --mode deep --save
sudo mtu-tuner
```

برای مشاهده پیش‌نمایش یک تغییر بدون اعمال آن (عدد و نام رابط نمونه هستند):

```bash
sudo mtu-tuner apply --target 1.1.1.1 --interface ens3 --mtu 1420 --temporary --dry-run
```

عدد ۱۴۲۰ الزاماً بهترین MTU برای سرور شما نیست. نتیجه هر مسیر مستقل است. ابتدا تست کنید؛ تغییر واقعی را با دسترسی کنسول پشتیبان و مکانیزم بازگشت انجام دهید. نبود پاسخ ICMP به‌تنهایی اثبات محدودیت MTU نیست.

### به‌روزرسانی

```bash
cd ~/mtu-tuner
git pull --ff-only
sudo bash install.sh
mtu-tuner --version
```

مسیر بالا را با مسیر واقعی کلون جایگزین کنید. پیش از نصب مجدد کد را بررسی و تغییرات حل‌نشده شبکه را تعیین تکلیف کنید. اگر کلون قبلی موجود نیست، در پوشه‌ای تازه دوباره پروژه را کلون کنید. تاریخچه حفظ می‌شود. در صورت وجود نسخه تک‌فایلی قدیمی، بخش [مهاجرت نسخه ۱](#migrate-from-the-legacy-single-file-version-1) را بخوانید؛ نصب‌کننده به‌صورت خودکار فایل ناشناخته را حذف نمی‌کند.

### حذف برنامه

ابتدا سرویس مانیتورینگ نصب‌شده به‌صورت دستی را متوقف کنید. با `sudo mtu-tuner history` شناسه تغییرات را ببینید و در صورت نیاز با `sudo mtu-tuner rollback TRANSACTION_ID` از آخرین تغییر به اولین تغییر بازگردانید. سپس:

```bash
sudo bash /usr/local/lib/mtu-tuner/uninstall.sh
```

اگر عمداً قصد نگهداری تنظیمات اعمال‌شده را دارید:

```bash
sudo bash /usr/local/lib/mtu-tuner/uninstall.sh --keep-changes
```

فایل‌های تاریخچه و پشتیبان باقی می‌مانند. راهنمای کامل‌تر: [راهنمای فارسی](docs/راهنمای-فارسی.md) و [گزارش تست‌ها و محدودیت‌ها](docs/TEST-REPORT.md).
