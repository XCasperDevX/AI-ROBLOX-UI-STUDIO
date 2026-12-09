# SwissUI-Studio Runtime

`Runtime.luau` ist die kleine Hilfsbibliothek, die jeder React-Luau-Export aufruft (Texte formatieren,
Kinder-Listen, StyleRules anlegen, Animationen). Sie gibt es auf zwei Arten:

| `runtime` in `rui.project.json` | Was der Export enthaelt |
|---|---|
| `embedded` (Standard) | eine Kopie von `Runtime.luau` pro UI, funktioniert ohne Wally |
| `package` | nur eine kleine `Runtime.luau`, die das Paket `SwissUIRuntime` aus `Packages` laedt und die Version prueft |

Mit `package` benutzen alle UIs eines Spiels dasselbe Modul. Eine Korrektur kommt per `wally install`
an, ohne dass eine UI neu exportiert wird.

Spielprojekt (`wally.toml`):

```toml
[dependencies]
SwissUIRuntime = "roswiss/swissui-runtime@1.0.0"
```

Solange das Paket nicht im Wally-Index liegt (Veroeffentlichen entscheidet der Rechteinhaber, siehe
`LICENSE`), den Ordner `export/react-luau/runtime/` als lokales Paket einbinden, z. B. mit Rojo direkt
nach `ReplicatedStorage.Packages.SwissUIRuntime` (`default.project.json` liegt bei).

Versionen: `Runtime.version` und `wally.toml` tragen dieselbe Nummer (ein Test prueft das). Jeder Export
nennt die Mindestversion; passt sie nicht, bricht das Laden mit einer Meldung ab, die beide Nummern nennt.
Neue Funktionen erhoehen die Minor-, geaenderte Schnittstellen die Major-Version.

`wally install` ersetzt den `Packages`-Ordner: `rojo serve` vorher stoppen.
