#!/bin/bash
# Test only the address parser. No namespace, DHCP or administrator access needed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=/dev/null
source <(sed -n '/^private_ip() {/,/^}/p; /^read_plan() {/,/^}/p; /^valid_lease() {/,/^}/p' "$here/start")
for good in 10.0.0.1 172.16.0.1 172.31.255.254 192.168.10.2; do private_ip "$good"; done
for bad in 0.0.0.0 192.0.2.3 172.32.0.1 172.15.0.1 10.0.0.255 10.0.1.0 10.256.4.3 10.1.888.1 10.1.1.001 10.1.1.3/24; do
  if private_ip "$bad"; then exit 1; fi
done
peer=
read_plan <<<"10.20.30.5 10.20.30.1 10.40.50.9 10.90.10.1"
[[ $peer == 10.90.10.2 ]]
valid_lease 10.20.30.7
for bad in 10.40.50.9 10.20.30.5 10.20.30.1 10.20.30.0; do
  if valid_lease "$bad"; then exit 1; fi
done
for bad in \
  "10.20.30.5 10.20.30.1 10.40.50.9" \
  "10.20.30.5 10.20.30.5 10.40.50.9 10.90.10.1" \
  "10.20.30.5 10.20.31.1 10.40.50.9 10.90.10.1" \
  "10.20.30.5 10.20.30.1 10.20.30.9 10.90.10.1" \
  "10.20.30.5 10.20.30.1 10.40.50.9 10.20.30.1" \
  "10.20.30.5 10.20.30.1 10.40.50.9 10.40.50.1" \
  "10.20.30.5 10.20.30.1 10.40.50.9 10.90.10.2" \
  "10.20.30.5 10.20.30.1 10.40.50.9 10.90.10.1 extra"; do
  if read_plan <<<"$bad"; then exit 1; fi
done
echo 'CloudKey address and DHCP validation passed'

# Intercept the namespace wrapper. A test must never change firewall state.
# shellcheck source=/dev/null
source <(sed -n '/^restrict_network() {/,/^}/p' "$here/start")
ns() { printf '%s\n' "$*"; }
read_plan <<<"10.20.30.5 10.20.30.1 10.40.50.9 10.90.10.1"
check=$(mode=check restrict_network)
live=$(mode=run restrict_network)
for policy in INPUT OUTPUT FORWARD; do
  grep -Fxq "iptables -P $policy DROP" <<<"$check"
done
[[ $check != *"10.40.50.9"* && $live == "$check"* ]]
grep -Fq 'OUTPUT -o fcuplink -d 10.40.50.9 -p udp' <<<"$live"
grep -Fq 'INPUT -i cam0 -s 10.90.10.1 -d 10.90.10.2 -p tcp --dport 1984' <<<"$check"
grep -Fq 'INPUT -i cam0 -s 10.90.10.1 -d 10.90.10.2 -p tcp --dport 8554' <<<"$check"
echo 'CloudKey standby and live rule generation passed'
