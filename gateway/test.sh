#!/bin/bash
# Run only pure checks and the lease hook in an empty directory on Linux.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 -B "$here/test_recovery.py"
tmp=$(mktemp -d)
trap 'rm -f -- "$tmp/lease" "$tmp/lease.new" "$tmp/rules"; rmdir "$tmp"' EXIT
cd "$tmp"
sed -n '/^local_ip() {/,/^}/p; /^lease_ok() {/,/^}/p' "$here/start" >rules
# shellcheck source=/dev/null
source ./rules
# shellcheck disable=SC2034
prefix=192.0.2
for addr in 192.0.2.2 192.0.2.254; do local_ip "$addr"; done
for bad in 192.0.2.0 192.0.2.1 192.0.2.255 192.0.2.256 192.0.2.02 192.0.3.8 192.0.2.a; do
  if local_ip "$bad"; then exit 1; fi
done
export ip=192.0.2.23 lease=3600 subnet=255.255.255.0
"$here/dhcp" bound
read -r addr _ <lease
lease_ok
[[ $(stat -c %a lease) = 600 ]]
"$here/dhcp" renew
lease_ok
ip=192.0.2.25 "$here/dhcp" renew
if lease_ok; then exit 1; fi
echo "$addr 0" >lease
if lease_ok; then exit 1; fi
"$here/dhcp" deconfig
[[ ! -e lease ]]
if lease=03600 "$here/dhcp" bound || lease=4294967296 "$here/dhcp" bound || ip="a b" "$here/dhcp" bound || lease=30 "$here/dhcp" bound || lease=garbage "$here/dhcp" bound || subnet=255.255.0.0 "$here/dhcp" bound; then exit 1; fi
[[ ! -e lease ]]
echo 'Passed subnet, address, lease, expiry, renewal, change and deconfiguration checks'
