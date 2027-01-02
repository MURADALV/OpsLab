#!/usr/bin/env bash
# Prepares the fixtures for AT-15 and AT-16, runs test_mounts.py as the user who called
# sudo, and removes the fixtures. Use it only on a test machine.
#
# Usage, from the repository: sudo bash tests/acceptance/run_mount_tests.sh
#
# All mounts exist only in a private mount namespace, so other processes never see them.
# On the host it creates, and later removes, one directory in /var/tmp, its loop devices
# and one LVM volume group on a loop device.
set -euo pipefail
export LC_ALL=C LVM_SUPPRESS_FD_WARNINGS=1

script=$(readlink -f "$0")
repository=$(dirname "$(dirname "$(dirname "$script")")")
python=$repository/.venv/bin/python

fail() {
    echo "error: $*" >&2
    exit 1
}

# The device of each fixture, by name.
declare -A device

# ---------------------------------------------------------------- inside the namespace

attach() { # SOURCE DIRECTORY [OPTION...]: mount on a new or existing directory
    local source=$1 target=$2
    shift 2
    mkdir -p "$target"
    mount "$@" "$source" "$target"
}

run_tests() { # [NAME=VALUE...] COMMAND...: OpsLab and pytest never run as root
    (
        cd "$repository"
        setpriv --reuid "$SUDO_UID" --regid "$SUDO_GID" --init-groups --inh-caps=-all \
            env PYTHONDONTWRITEBYTECODE=1 "$@"
    )
}

prepare_groups() {
    local at=$1
    attach "${device[a]}" "$at/a"
    mkdir "$at/a/directory"
    attach "${device[a]}" "$at/a-longer"
    attach "$at/a/directory" "$at/bind" --bind
    attach "${device[b]}" "$at/b"
    attach "${device[lvm]}" "$at/lvm"
    # Without --no-canonicalize, mount would replace this name with the one in /dev/mapper.
    attach "$(readlink -f "${device[lvm]}")" "$at/lvm-dm" --no-canonicalize --types ext4
    attach tmpfs "$at/tmpfs" --types tmpfs
    attach "${device[squashfs]}" "$at/squashfs" --types squashfs --options ro
    if [[ -n ${device[btrfs]:-} ]]; then
        attach "${device[btrfs]}" "$at/btrfs-top"
        btrfs subvolume create "$at/btrfs-top/a" >/dev/null
        btrfs subvolume create "$at/btrfs-top/b" >/dev/null
        umount "$at/btrfs-top"
        attach "${device[btrfs]}" "$at/btrfs-a" --options subvol=a
        attach "${device[btrfs2]}" "$at/btrfs-b" --options subvol=b
    fi
}

prepare_visible() {
    local at=$1
    attach "${device[stacked-below]}" "$at/stacked"
    attach "${device[stacked-top]}" "$at/stacked"

    # The older mount is moved on top of the newer one.
    attach "${device[moved-older]}" "$at/moved-from"
    attach "${device[moved-newer]}" "$at/moved"
    mount --move "$at/moved-from" "$at/moved"

    # A mount on the parent directory hides `sub`, which then does not exist.
    attach "${device[missing-child]}" "$at/missing/sub"
    attach "${device[missing-parent]}" "$at/missing"

    # The same, but the covering filesystem has its own directory `sub`.
    attach "${device[exists-child]}" "$at/exists/sub"
    attach "${device[exists-parent]}" "$at/exists"
    mkdir "$at/exists/sub"

    # The same path below a hidden and below a visible parent.
    attach "${device[twice-child]}" "$at/twice/sub"
    attach "${device[twice-parent]}" "$at/twice"
    attach "${device[twice-top]}" "$at/twice/sub"

    attach "${device[beside-b]}" "$at/pa-b"
    attach "${device[beside]}" "$at/pa"

    attach "${device[aliases]}" "$at/aliases/1"
    attach "${device[aliases]}" "$at/aliases/2"
    attach "${device[aliases]}" "$at/aliases/3"

    attach "${device[covered]}" "$at/covered/1"
    attach "${device[covered]}" "$at/covered/2"
    attach "${device[covering]}" "$at/covered/2"

    attach "${device[below]}" "$at/below/1"
    attach "${device[below]}" "$at/below/directory/2"
    attach tmpfs "$at/below/directory" --types tmpfs

    attach "${device[private-alias]}" "$at/open"
    attach "${device[private-alias]}" "$at/private/alias"
    attach "${device[private-primary]}" "$at/private/primary"
    chmod 0700 "$at/private"
}

inside_namespace() {
    local work=$1 name path number result=0
    local root=$work/mnt
    while read -r name path; do
        device[$name]=$path
    done <"$work/devices"

    mount --types tmpfs --options mode=0755 tmpfs "$root"
    for name in "${!device[@]}"; do
        number=$(lsblk --nodeps --noheadings --raw --output MAJ:MIN "${device[$name]}")
        echo "$name $number"
    done >"$root/devices"
    chmod 0644 "$root/devices"
    mkdir "$root/groups" "$root/visible"
    prepare_groups "$root/groups"
    prepare_visible "$root/visible"

    run_tests OPSLAB_FIXTURES="$root" "$python" -m pytest -p no:cacheprovider --no-header -rP \
        -k "not over_root" tests/acceptance/test_mounts.py || result=1

    # Running programs keep the old root, so the tests can still start after this.
    mount "${device[covering-root]}" /
    run_tests OPSLAB_ROOT_COVERED=1 "$python" -m pytest -p no:cacheprovider --no-header -rP \
        -k over_root tests/acceptance/test_mounts.py || result=1
    return "$result"
}

if [[ ${1:-} == --inside ]]; then
    inside_namespace "$2"
    exit
fi

# ---------------------------------------------------------------- on the host

[[ $EUID -eq 0 ]] || fail "run this script with sudo"
[[ -n ${SUDO_UID:-} && $SUDO_UID -ne 0 ]] || fail "start it with sudo from a normal user"
[[ -x $python ]] || fail "$python is missing; create the virtual environment first"

# shellcheck source=/dev/null
distribution=$(. /etc/os-release && echo "$ID")
tools=(findmnt losetup lsblk lvcreate mkfs.ext4 mksquashfs setpriv udevadm unshare)
# The Btrfs test is limited to Ubuntu.
[[ $distribution != ubuntu ]] || tools+=(btrfs mkfs.btrfs)
missing=()
for tool in "${tools[@]}"; do
    command -v "$tool" >/dev/null || missing+=("$tool")
done
[[ ${#missing[@]} -eq 0 ]] ||
    fail "missing: ${missing[*]} (packages lvm2, squashfs-tools, and btrfs-progs on Ubuntu)"

work=$(mktemp --directory /var/tmp/opslab-at.XXXXXX)
chmod 0755 "$work"
files=("$work/devices")
loops=()
volume_group=

# Removes only what this script created, by exact name. rmdir refuses a directory that
# still holds something, so nothing unexpected can be deleted.
cleanup() {
    local status=$? item
    set +e
    udevadm settle
    if [[ -n $volume_group ]]; then
        vgremove --devices "${device[pv]}" --yes --quiet "$volume_group" >/dev/null
    fi
    for item in "${loops[@]}"; do
        losetup --detach "$item"
    done
    for item in "${files[@]}"; do
        rm -f -- "${item:?}"
    done
    rmdir "${work:?}/mnt" "${work:?}" || echo "warning: $work was not removed" >&2
    exit "$status"
}
trap cleanup EXIT
mkdir "$work/mnt"

add_image() { # NAME SIZE_IN_MIB: attach an image; one that exists keeps its content
    local image=$work/$1.img
    files+=("$image")
    [[ -e $image ]] || truncate --size "${2}M" "$image"
    device[$1]=$(losetup --find --show "$image")
    loops+=("${device[$1]}")
}

make_ext4() {
    mkfs.ext4 -q -F "$1"
}

echo "Preparing the fixtures in $work"
names=(
    stacked-below stacked-top moved-older moved-newer missing-child missing-parent
    exists-child exists-parent twice-child twice-parent twice-top beside beside-b
    aliases covered covering below private-alias private-primary covering-root
)
size=16
for name in "${names[@]}"; do
    add_image "$name" "$size"
    make_ext4 "${device[$name]}"
    size=$((size + 2)) # Every filesystem has another size.
done

# These two have the same size on purpose.
for name in a b; do
    add_image "$name" 16
    make_ext4 "${device[$name]}"
done

# With --devices, LVM looks only at this loop device and does not change its devices file.
add_image pv 32
pvcreate --devices "${device[pv]}" --quiet "${device[pv]}" >/dev/null
volume_group=opslab_at_$$
vgcreate --devices "${device[pv]}" --quiet "$volume_group" "${device[pv]}" >/dev/null
lvcreate --devices "${device[pv]}" --quiet --yes --extents 100%FREE --name data \
    "$volume_group" >/dev/null
udevadm settle
device[lvm]=/dev/mapper/$volume_group-data
make_ext4 "${device[lvm]}"

files+=("$work/squashfs.img")
mksquashfs "$repository/docs" "$work/squashfs.img" -quiet -no-progress >/dev/null
add_image squashfs 0

if [[ $distribution == ubuntu ]]; then
    add_image btrfs 256
    add_image btrfs2 256
    mkfs.btrfs --quiet "${device[btrfs]}" "${device[btrfs2]}"
    btrfs device scan "${device[btrfs]}" "${device[btrfs2]}" >/dev/null
fi

for name in "${!device[@]}"; do
    echo "$name ${device[$name]}"
done >"$work/devices"

unshare --mount --propagation private bash "$script" --inside "$work"
