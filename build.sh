#!/usr/bin/env bash
# =============================================================================
#  RuleBox — one-command build for Linux and macOS
#    Linux : release/RuleBox-<ver>-<arch>.AppImage, rulebox_<ver>_<arch>.deb, .tar.gz
#    macOS : release/RuleBox-<ver>-macOS-<arch>.dmg (+ .zip of RuleBox.app)
#  Usage:  ./build.sh        (needs Python 3.10+; set PYTHON=python3.12 to choose one)
# =============================================================================
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
VERSION="$("$PY" -c "import re,io;print(re.search(r'APP_VERSION = \"(.+?)\"', io.open('rulebox/__init__.py').read()).group(1))")"
ARCH="$(uname -m)"
echo "==> Building RuleBox $VERSION for $(uname -s) $ARCH"

[ -x .venv/bin/python ] || "$PY" -m venv .venv
VPY=.venv/bin/python
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet -r requirements-dev.txt

if [ -z "${RULEBOX_SKIP_TESTS:-}" ]; then
  echo "==> Running tests"
  QT_QPA_PLATFORM=offscreen "$VPY" -m pytest -q
fi

echo "==> PyInstaller"
rm -rf build dist release
mkdir -p release
"$VPY" -m PyInstaller --noconfirm --clean --log-level WARN rulebox.spec

case "$(uname -s)" in
  Darwin)
    # Ad-hoc signature: macOS then shows "unidentified developer" (right-click › Open) instead of "damaged".
    codesign --force --deep --sign - dist/RuleBox.app || true
    echo "==> DMG"
    STAGE=build/dmg && rm -rf "$STAGE" && mkdir -p "$STAGE"
    cp -R dist/RuleBox.app "$STAGE/" && ln -s /Applications "$STAGE/Applications"
    for try in 1 2 3; do  # hdiutil sometimes fails with "Resource busy" on CI machines
      hdiutil create -volname "RuleBox" -srcfolder "$STAGE" -ov -format UDZO         "release/RuleBox-$VERSION-macOS-$ARCH.dmg" && break
      [ "$try" = 3 ] && exit 1; sleep 5
    done
    (cd dist && ditto -c -k --keepParent RuleBox.app "../release/RuleBox-$VERSION-macOS-$ARCH.zip")
    ;;

  Linux)
    echo "==> AppImage"
    APPDIR=build/AppDir
    rm -rf "$APPDIR"
    mkdir -p "$APPDIR/usr/lib/rulebox" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
    cp -a dist/RuleBox/. "$APPDIR/usr/lib/rulebox/"
    install -m 755 packaging/linux/AppRun "$APPDIR/AppRun"
    cp packaging/linux/rulebox.desktop "$APPDIR/rulebox.desktop"
    cp packaging/linux/rulebox.desktop "$APPDIR/usr/share/applications/"
    cp assets/rulebox-256.png "$APPDIR/rulebox.png"
    cp assets/rulebox-256.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/rulebox.png"
    TOOL="build/appimagetool-$ARCH.AppImage"
    curl -fsSL -o "$TOOL" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
    chmod +x "$TOOL"
    ARCH="$ARCH" APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "release/RuleBox-$VERSION-$ARCH.AppImage"

    echo "==> .deb"
    DEB=build/deb
    DEBARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
    rm -rf "$DEB"
    mkdir -p "$DEB/DEBIAN" "$DEB/opt/rulebox" "$DEB/usr/bin" "$DEB/usr/share/applications"
    cp -a dist/RuleBox/. "$DEB/opt/rulebox/"
    ln -s /opt/rulebox/RuleBox "$DEB/usr/bin/rulebox"
    cp packaging/linux/rulebox.desktop "$DEB/usr/share/applications/"
    for s in 16 32 48 64 128 256 512; do
      mkdir -p "$DEB/usr/share/icons/hicolor/${s}x${s}/apps"
      cp "assets/rulebox-$s.png" "$DEB/usr/share/icons/hicolor/${s}x${s}/apps/rulebox.png"
    done
    cat > "$DEB/DEBIAN/control" <<EOF
Package: rulebox
Version: $VERSION
Section: utils
Priority: optional
Architecture: $DEBARCH
Maintainer: RuleBox contributors <rulebox@users.noreply.github.com>
Depends: libegl1, libxkbcommon-x11-0, libxcb-cursor0
Homepage: https://github.com/Tommyprivi/RuleBox
Description: Rule-based folder automation — a free, open-source alternative to Hazel
 RuleBox watches your folders and organizes files automatically with simple
 IF/THEN rules: move, rename, extract, sort photos by date and more. Offline.
EOF
    dpkg-deb --build --root-owner-group "$DEB" "release/rulebox_${VERSION}_${DEBARCH}.deb"
    tar -C dist -czf "release/RuleBox-$VERSION-linux-$ARCH.tar.gz" RuleBox
    ;;
  *)
    echo "Unsupported OS: $(uname -s). On Windows, run build.bat." >&2
    exit 1
    ;;
esac

echo "==> Done:"
ls -lh release
