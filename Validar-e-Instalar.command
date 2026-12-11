#!/bin/bash
# A validação usa cartões simulados. Preserva as aplicações já instaladas.
set -eu -o pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset PYTHONPATH PYTHONHOME
case "${1:-}" in
  --test-only|--no-open|"") ;;
  *) echo 'Opção desconhecida.' >&2; exit 2 ;;
esac
cd "$(dirname "$0")"
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
    echo 'Requer macOS 14 ou posterior e um Mac Apple Silicon.' >&2
    exit 1
fi
if [[ $(sw_vers -productVersion | cut -d. -f1) -lt 14 ]]; then echo 'Requer macOS 14 ou posterior.' >&2; exit 1; fi
xcodebuild -version
name="MiSTer SDCard Studio 2.9 RC1.app"
dest="$HOME/Applications/$name"
work=$(mktemp -d /private/tmp/MiSTerSD29.XXXXXXXX)
stage=
cleanup() {
    rm -rf "$work"
    if [[ -n "$stage" ]]; then rm -rf "$stage"; fi
}
trap cleanup EXIT
mkdir "$work/src"
echo 'A preparar uma cópia temporária e a confirmar o motor…'
cp -R *.swift *.lproj Info.plist MiSTerSD.xcodeproj tools.py prepare_rc.py Tests make-icon.sh MiSTer.svg XTREME.png "$work/src/"
/usr/bin/python3 -I -B prepare_rc.py "$work/src"
cd "$work/src"
echo 'A testar o motor com cartões simulados…'
/usr/bin/python3 -B -m unittest discover -s Tests
echo 'A verificar a interface, o histórico e a comunicação com o simulador…'
xcrun swiftc -parse-as-library -swift-version 5 Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift Master.swift History.swift Seal.swift Model.swift Fusion.swift Tests/ModelChecks.swift -o "$work/model"
"$work/model"
xcrun swiftc -parse-as-library -swift-version 5 Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift History.swift Tests/HistoryChecks.swift -o "$work/history"
"$work/history"
/bin/sh Tests/check-bridge.sh
echo 'A compilar a 2.9 RC1 para Apple Silicon…'
xcodebuild -quiet -project MiSTerSD.xcodeproj -scheme MiSTerSD -configuration Release -destination 'platform=macOS,arch=arm64' -derivedDataPath "$work/build" build
app="$work/build/Build/Products/Release/$name"
validate() {
    local plist="$1/Contents/Info.plist"
    codesign --verify --strict "$1"
    [[ $(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$plist") == pt.ultimatemister.MiSTerSDStudio.RC29 ]]
    [[ $(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$plist") == 2.9.0 ]]
    [[ $(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$plist") == 37 ]]
    cmp tools.py "$1/Contents/Resources/tools.py"
}
validate "$app"
echo '2.9.0 RC1 · build 37 · testes e compilação concluídos.'
if [[ ${1:-} == --test-only ]]; then exit 0; fi
mkdir -p "$HOME/Applications"
if [[ -e "$dest" || -L "$dest" ]]; then
    echo 'Já existe uma aplicação com este nome. Ficou intacta.' >&2
    exit 1
fi
stage=$(mktemp -d "$HOME/Applications/.MiSTerSD29.XXXXXXXX")
ditto "$app" "$stage/$name"
validate "$stage/$name"
/usr/bin/python3 -I -B - "$stage/$name" "$dest" <<'PY'
import ctypes, os, sys
rename=ctypes.CDLL(None,use_errno=True).renamex_np
rename.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
if rename(os.fsencode(sys.argv[1]),os.fsencode(sys.argv[2]),4):
    code=ctypes.get_errno()
    raise OSError(code,os.strerror(code))
PY
echo "Instalação concluída em $dest"
if [[ ${1:-} != --no-open ]]; then open "$dest"; fi
