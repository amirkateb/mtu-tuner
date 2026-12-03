# Verification report — 2.0.0

Date: 2026-12-03 UTC. Environment: Debian GNU/Linux 13 (trixie), Python 3.13.5, iproute2 and iputils. Netplan, NetworkManager, ifquery, tracepath, iperf3 and nft were not installed in the test environment. All network mutations in the integration suite were inside isolated user, network and mount namespaces, not the host network. Systemd was not running as a service manager in the test environment. The detached watchdog path was exercised, not the systemd-run path.

## Passed

| Test category | Result |
|---|---|
| Python compilation and Bash syntax checks | PASS |
| Automated unit tests (including simulated exact fragmentation boundary, loss, false positives, IPv6, file rollback, backend planning, route metric formats) | 30/30 PASS |
| Real veth IPv4 ICMP discovery (1500-byte ceiling) | PASS |
| Real veth IPv6 ICMP discovery (1500-byte ceiling) | PASS |
| Dry-run preserves original MTU | PASS |
| Temporary apply, validation and explicit rollback | PASS |
| Failure at 1450 with peer MTU 1420; transaction not committed | PASS |
| Independent watchdog restores MTU after main process SIGKILL | PASS |
| Host-scoped route MTU + advmss, readback and rollback | PASS |
| Monitor JSONL against real veth peer | PASS |
| Probe above current interface MTU, then restore original | PASS |
| Cooperating UDP echo with 1420-byte IP packet | PASS |
| Isolated install, upgrade, uninstall | PASS |
| Read-only status without Netplan; JSON, CSV, HTML smoke checks | PASS |

Raw logs: `unit-tests.log`, `integration-tests.log`, `install-tests.log` in this directory. Scripts can be rerun from the package root. The logs show the successful final test run; earlier iterations uncovered and corrected a sysfs namespace assumption and an iproute2 JSON metrics list/dict mismatch.

## Not validated in this environment

- A real routed three-node PTB test: the sandbox's read-only `/proc/sys` prevented enabling IPv4/IPv6 forwarding. Exact PMTU boundary handling is covered by simulated probe/parse unit cases, and the real veth smaller-peer failure and rollback were exercised, but routed PTB was not verified end-to-end.
- Actual persistent configuration on Netplan, NetworkManager, networkd, ifupdown, WireGuard/OpenVPN or an active systemd manager, including restart/reboot validation. Netplan and NetworkManager planning was tested with mock command output; configuration file backup/restore and WireGuard directive editing were unit-tested. A production rollout must verify the selected native backend on a disposable VM or a server with console access.
- systemd-run watchdog and real SSH disconnect/reconnect, nftables and global kernel sysctl mutations, throughput with iperf3, actual HTTP/Telegram/Webhook endpoints, DNS/network reachability outside the isolated test network, and compatibility on other distributions/Python releases. These are implemented but not fully integration-tested. Do not treat them as production-certified.
- Real PMTU black-hole diagnosis is heuristic. Full RFC 8899/DPLPMTUD, directional probing of all transport flows and automatic global MTU optimization across all destinations are not guaranteed. Strict zero-loss validation is intentionally used for recommending a change; loss thresholds are not used to auto-accept a lossy MTU. CPU load averages are reported, not precise per-process CPU utilization.
- No independent external security audit has been performed. No host configuration was intentionally changed during testing; installation tests used temporary mounts.

## Rollout recommendation

1. Run `doctor`, `status`, then read-only discovery on your actual target(s).
2. Use `--dry-run`, check interface and backend, and test with console/out-of-band access.
3. Test temporary mode and rollback first; use persistent mode only after confirming the native configuration is correct. Verify after reconnect/reboot.
