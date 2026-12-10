#!/bin/sh
# Executar a partir da raiz do projeto. Este teste nunca inclui o motor de acesso a cartões.
set -eu
base=$(mktemp -d)
trap 'rm -rf "$base"' EXIT
app="$base/Sim.app/Contents"
mkdir -p "$app/Resources" "$app/MacOS"
cp Tests/stub.py "$app/Resources/tools.py"
printf 'enum EngineSeal { static let sha256 = "%s" }\n' "$(shasum -a 256 Tests/stub.py | cut -d' ' -f1)" > "$base/TestSeal.swift"
xcrun swiftc -parse-as-library -swift-version 5 Card.swift Master.swift Model.swift Fusion.swift History.swift Language.swift EngineText.swift ViewsText.swift HistoryText.swift "$base/TestSeal.swift" Tests/Bridge.swift -o "$app/MacOS/Sim"
"$app/MacOS/Sim"
