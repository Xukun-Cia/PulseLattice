#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="pulselattice"
VERSION="1.1.0"
ARCH="all"
PKG_DIR="${ROOT}/dist/${NAME}_${VERSION}_${ARCH}"
DEB_PATH="${ROOT}/dist/${NAME}_${VERSION}_${ARCH}.deb"

rm -rf "${PKG_DIR}" "${DEB_PATH}"
mkdir -p \
  "${PKG_DIR}/DEBIAN" \
  "${PKG_DIR}/usr/bin" \
  "${PKG_DIR}/usr/lib/python3/dist-packages/pulselattice" \
  "${PKG_DIR}/usr/share/applications" \
  "${PKG_DIR}/usr/share/doc/${NAME}"

install -m 0755 "${ROOT}/bin/pulselattice" "${PKG_DIR}/usr/bin/pulselattice"
install -m 0644 "${ROOT}/pulselattice/"*.py "${PKG_DIR}/usr/lib/python3/dist-packages/pulselattice/"
install -m 0644 "${ROOT}/data/pulselattice.desktop" "${PKG_DIR}/usr/share/applications/pulselattice.desktop"
install -m 0644 "${ROOT}/README.md" "${PKG_DIR}/usr/share/doc/${NAME}/README.md"
install -m 0644 "${ROOT}/LICENSE" "${PKG_DIR}/usr/share/doc/${NAME}/copyright"

cat > "${PKG_DIR}/DEBIAN/control" <<EOF
Package: ${NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Depends: python3 (>= 3.8), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, python3-cairo, python3-psutil
Maintainer: Xukun-Cia <noreply@users.noreply.github.com>
Description: Compact always-on-top CPU/GPU resource monitor
 PulseLattice is a small floating telemetry window for Ubuntu that shows
 real-time CPU utilization, system memory, NVIDIA GPU utilization and VRAM.
 The window stays above other applications and can be dragged freely.
EOF

cat > "${PKG_DIR}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF
chmod 0755 "${PKG_DIR}/DEBIAN/postinst"

dpkg-deb --build --root-owner-group "${PKG_DIR}" "${DEB_PATH}"
echo "Built ${DEB_PATH}"
ls -lh "${DEB_PATH}"
