FROM ghcr.io/openbao/openbao@sha256:6e7c059d654591ae0bc342e9d86d7f8e8c63ecc3353d1b7ea9087da302969908
# OpenBao 2.7.4 is pinned; remediate CVE-2026-124747 in its Alpine userland.
# The package manager verifies signed repository packages. Require the fixed
# version or newer, including the BusyBox split packages. Never downgrade.
USER 0:0
RUN apk upgrade --no-cache && \
    apk add --no-cache --upgrade 'busybox>=1.38.0-r12' 'busybox-binsh>=1.38.0-r12' 'ssl_client>=1.38.0-r12'
USER 10001:10001
