# Smart MTU Auto Tuner · 2.0.0

**by amirkateb** | Linux MTU discovery, diagnostics and reversible tuning

Netplan is **not** required. A modular Python 3.9+ standard-library implementation is launched through Bash; no pip packages, downloads, or network reconfiguration occur at installation. The interactive terminal has 24 tools; every critical operation also has a CLI.

## Quick start

```sh
unzip smart-mtu-auto-tuner-v2.0.0.zip
cd mtu-tuner-2.0.0
./mtu-tuner doctor
./mtu-tuner status
./mtu-tuner discover --target 1.1.1.1 --mode balanced --save
sudo ./mtu-tuner              # interactive menu (mutations require root)
sudo bash install.sh          # optional system-wide installation
mtu-tuner --help
```

You may also run `bash mtu-tuner.sh` from the extracted directory. Keep its sibling `launch.py` and `mtutuner/` modules. Run `sudo bash uninstall.sh` to remove an installed copy after rolling back committed transactions; `--keep-changes` explicitly preserves them. History is always kept. No network service is restarted by the installer.

### Dependencies

| Platform | Required packages (install yourself, if missing) | Optional tools |
|---|---|---|
| Debian / Ubuntu | `sudo apt install python3 iproute2 iputils-ping util-linux` | `iputils-tracepath iperf3 curl nftables` |
| RHEL / Rocky / AlmaLinux / Fedora | `sudo dnf install python3 iproute iputils util-linux` | `iperf3 curl nftables` |
| Alpine (Python 3.9+) | `apk add python3 bash iproute2 iputils util-linux` | `iperf3 curl nftables` |
| Arch | `sudo pacman -S python iproute2 iputils util-linux` | `iperf3 curl nftables` |

Use the iputils implementation of ping, not a BusyBox ping with incomplete DF options. Discovery is usable without root where ping privileges permit it; `-M probe` may fall back to `-M do`. Linux only. Persistent backend availability depends on the active manager and config, not the distribution name. Package names may vary with release.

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
