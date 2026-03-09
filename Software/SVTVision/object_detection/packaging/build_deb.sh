#!/bin/bash
# Build svtvision_<version>_amd64.deb
#
# Run on the DEVELOPMENT MACHINE (Mac/Linux), not on the MS-R1.
# The resulting .deb contains all source code and can be transferred to the
# MS-R1 via USB or SCP and installed with: sudo dpkg -i svtvision_*.deb
#
# Run from: object_detection/packaging/
# Requires: dpkg-deb   macOS: brew install dpkg   Linux: sudo apt install dpkg
set -e

PKG="svtvision"
VERSION="${1:-1.0.0}"   # Pass version as first arg: bash build_deb.sh 1.1.0
ARCH="amd64"
STAGE="build/${PKG}_${VERSION}_${ARCH}"
SRC="$(cd .. && pwd)"  # object_detection/

echo "[build_deb] Version: ${VERSION}"
echo "[build_deb] Source:  ${SRC}"
echo "[build_deb] Staging: ${STAGE}"

# Clean previous build
rm -rf build
mkdir -p "${STAGE}/DEBIAN"
mkdir -p "${STAGE}/opt/svtvision"
mkdir -p "${STAGE}/lib/systemd/system"
mkdir -p "${STAGE}/usr/local/bin"

# ── Copy source files ──────────────────────────────────────────────────────
cp -r "${SRC}/svtvision"        "${STAGE}/opt/svtvision/"
cp -r "${SRC}/dashboard"        "${STAGE}/opt/svtvision/"
cp -r "${SRC}/config"           "${STAGE}/opt/svtvision/"
cp    "${SRC}/requirements.txt" "${STAGE}/opt/svtvision/"

# Remove build artifacts that don't belong in the package
find "${STAGE}/opt/svtvision" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
rm -rf "${STAGE}/opt/svtvision/dashboard/dashboard-screenshots"

# ── Pre-download Python wheels for Linux amd64 (offline install on MS-R1) ──
# Targeting Debian 12 (manylinux, Python 3.11, x86_64).
# Two-pass strategy:
#   Pass 1 — binary wheels for platform-specific packages (numpy, scipy, etc.)
#             Uses --only-binary :all: as required by pip when --platform is set.
#   Pass 2 — sdist-only pure-Python packages (filterpy) downloaded without
#             platform constraints; they contain no native code so any platform works.
echo "[build_deb] Downloading Python wheels for Linux amd64 / Python 3.11..."
WHEELS="${STAGE}/opt/svtvision/wheels"
mkdir -p "${WHEELS}"

# Pass 1: binary wheels (excludes sdist-only packages)
TMP_REQS=$(mktemp)
grep -v "^filterpy" "${SRC}/requirements.txt" > "${TMP_REQS}"
pip download \
    --platform manylinux_2_35_x86_64 \
    --platform manylinux_2_34_x86_64 \
    --platform manylinux_2_17_x86_64 \
    --platform linux_x86_64 \
    --python-version 311 \
    --implementation cp \
    --only-binary :all: \
    --dest "${WHEELS}" \
    -r "${TMP_REQS}"
rm "${TMP_REQS}"

# Pass 2: filterpy — sdist only, no binary wheel exists.
# --no-deps avoids pulling Mac-specific matplotlib/numpy alongside it;
# those deps are already covered by the Linux wheels in pass 1.
pip download --no-deps --dest "${WHEELS}" "filterpy>=1.4.5"

echo "[build_deb] Wheels downloaded: $(ls "${WHEELS}" | wc -l | tr -d ' ') files."

# ── DEBIAN control files ───────────────────────────────────────────────────
cp debian/control   "${STAGE}/DEBIAN/control"
cp debian/postinst  "${STAGE}/DEBIAN/postinst"  && chmod 755 "${STAGE}/DEBIAN/postinst"
cp debian/prerm     "${STAGE}/DEBIAN/prerm"     && chmod 755 "${STAGE}/DEBIAN/prerm"
cp debian/postrm    "${STAGE}/DEBIAN/postrm"    && chmod 755 "${STAGE}/DEBIAN/postrm"

# Stamp the version into the control file and compute installed size
sed -i.bak "s/^Version:.*/Version: ${VERSION}/" "${STAGE}/DEBIAN/control" && rm "${STAGE}/DEBIAN/control.bak"
INSTALLED_KB=$(du -sk "${STAGE}" | cut -f1)
sed -i.bak "s/^Installed-Size:.*/Installed-Size: ${INSTALLED_KB}/" "${STAGE}/DEBIAN/control" && rm "${STAGE}/DEBIAN/control.bak"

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
echo "Transfer to MS-R1 and install (no git required):"
echo "  scp build/${PKG}_${VERSION}_${ARCH}.deb user@<ms-r1-ip>:~/"
echo "  ssh user@<ms-r1-ip> 'sudo dpkg -i ${PKG}_${VERSION}_${ARCH}.deb'"
echo "  # Then copy models to /opt/svtvision/models/"
echo "  # Then: sudo systemctl start svtvision"
