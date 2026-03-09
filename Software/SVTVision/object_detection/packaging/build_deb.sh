#!/bin/bash
# Build svtvision_<version>_amd64.deb
# Run from: object_detection/packaging/
# Requires: dpkg-deb (install with: sudo apt install dpkg)
set -e

PKG="svtvision"
VERSION="1.0.0"
ARCH="amd64"
STAGE="build/${PKG}_${VERSION}_${ARCH}"
SRC="$(cd .. && pwd)"  # object_detection/

echo "[build_deb] Source: ${SRC}"
echo "[build_deb] Staging: ${STAGE}"

# Clean previous build
rm -rf build
mkdir -p "${STAGE}/DEBIAN"
mkdir -p "${STAGE}/opt/svtvision"
mkdir -p "${STAGE}/lib/systemd/system"
mkdir -p "${STAGE}/usr/local/bin"

# ── Copy source files ──────────────────────────────────────────────────────
cp -r "${SRC}/svtvision"      "${STAGE}/opt/svtvision/"
cp -r "${SRC}/dashboard"      "${STAGE}/opt/svtvision/"
cp -r "${SRC}/config"         "${STAGE}/opt/svtvision/"
cp    "${SRC}/requirements.txt" "${STAGE}/opt/svtvision/"

# ── DEBIAN control files ───────────────────────────────────────────────────
cp debian/control   "${STAGE}/DEBIAN/control"
cp debian/postinst  "${STAGE}/DEBIAN/postinst"  && chmod 755 "${STAGE}/DEBIAN/postinst"
cp debian/prerm     "${STAGE}/DEBIAN/prerm"     && chmod 755 "${STAGE}/DEBIAN/prerm"

# ── systemd service ────────────────────────────────────────────────────────
cp debian/svtvision.service "${STAGE}/lib/systemd/system/svtvision.service"

# ── Launcher script ────────────────────────────────────────────────────────
cat > "${STAGE}/usr/local/bin/svtvision" << 'LAUNCHER'
#!/bin/bash
exec /opt/svtvision/venv/bin/python /opt/svtvision/dashboard/server.py "$@"
LAUNCHER
chmod 755 "${STAGE}/usr/local/bin/svtvision"

# ── Build ──────────────────────────────────────────────────────────────────
dpkg-deb --build --root-owner-group "${STAGE}"

echo ""
echo "Built: packaging/build/${PKG}_${VERSION}_${ARCH}.deb"
echo ""
echo "Install on MS-R1:"
echo "  sudo dpkg -i build/${PKG}_${VERSION}_${ARCH}.deb"
echo "  # Copy models to /opt/svtvision/models/"
echo "  sudo systemctl start svtvision"
