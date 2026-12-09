# Lokaler Bildgenerator (optional, selbst installieren)

Dritte Möglichkeit für die Grafiken (Icons, Rahmen, Hintergründe), neben ChatGPT von Hand und der OpenAI-Bild-API:
Die Bilder entstehen gratis und ohne Limit auf dem **eigenen PC mit eigener Grafikkarte**. Das ist freiwillig.
Jede Person muss den Bildgenerator selbst auf ihrem PC installieren, er ist nicht im Projekt enthalten.

![Vergleich ChatGPT und lokal](../docs/images/bild-optionen/vergleich.png)

Ehrliche Einschätzung: Mit vorhandenen ChatGPT-Bildern als Stilvorlage (FLUX.2 klein, Standard) kommen neue Icons nah an den ChatGPT-Stil heran.
Ganz neue, komplexe Motive gelingen ChatGPT besser. Ein Bild dauert auf einer RTX 3060 rund eine Minute.
Empfohlener Ablauf: den Stil einmal mit ChatGPT festlegen, dann weitere passende Icons lokal erzeugen.

## Voraussetzungen

- Windows 10/11
- NVIDIA-Grafikkarte mit 12 GB Grafikspeicher (z. B. RTX 3060 12 GB, 4070), aktueller Treiber
- 16 GB Arbeitsspeicher, rund 30 GB freier Speicherplatz, Internet für die Downloads

## Installation (einmal, rund 30 GB Download)

Im Repo-Ordner:

```powershell
powershell -ExecutionPolicy Bypass -File image-server\install.ps1
```

Das Skript installiert bei Bedarf Git und Python, richtet ComfyUI mit PyTorch in `C:\SwissUI-Image` ein und lädt die Modelle.
Es kann mehrfach laufen und überspringt, was schon da ist. Optionen:

- `-InstallDir D:\SwissUI-Image`: anderer Ort
- `-Models klein,zimage,sdxl`: welche Modelle (Standard: klein, zimage)
- `-Autostart`: beim Anmelden automatisch starten
- `-Firewall`: Port 8790 für andere PCs im Heimnetz freigeben (nur wenn die KI auf einem anderen PC arbeitet; Windows fragt nach Admin-Rechten)

Starten: `image-server\start.cmd`. Beim ersten Start entsteht `image-server\token.txt` (nicht im Repo, nicht teilen).

## Nutzung

```powershell
$env:SWISSUI_IMAGE_URL = "http://127.0.0.1:8790"     # oder die IP des Bild-PCs im Heimnetz
$env:SWISSUI_IMAGE_TOKEN = "<Inhalt von image-server\token.txt>"
python assets/tools/generate.py --backend local --only icon-atk
python assets/tools/postprocess.py --only icon-atk
```

Mit `--local-model klein` (Standard) schickt `generate.py` automatisch zwei vorhandene Rohbilder derselben Art als Stilvorlage mit (`--style-refs 0` schaltet das ab).
Im MCP-Server (`ai/rui_mcp.py`) heisst das Werkzeug `rui_image` (mit `style_refs`). Die beiden Variablen müssen in der Umgebung des MCP-Servers gesetzt sein.

```
KI / Repo  ──HTTP + Token──▶  server.py :8790  ──nur localhost──▶  ComfyUI :8188 (GPU)
                                   └─ BiRefNet (Freistellen), Real-ESRGAN (Hochskalieren)
```

## Modelle und Lizenzen

Alle erlauben kommerzielle Nutzung der erzeugten Bilder in Roblox-Spielen.

| Zweck | Modell | Lizenz |
|---|---|---|
| Bilder mit Stilvorlage (Standard) | FLUX.2 klein 4B | Apache 2.0 |
| Bilder nur aus Text | Z-Image Turbo (int8) | Apache 2.0 |
| Reserve | Stable Diffusion XL Base 1.0 | CreativeML OpenRAIL++-M |
| Text-Encoder für beide | Qwen3 4B (fp8) | Apache 2.0 |
| Freistellen | BiRefNet general (über rembg) | MIT |
| Hochskalieren | Real-ESRGAN x4plus, x4plus_anime_6B | BSD-3-Clause |

Bewusst **nicht** verwendet, weil nicht kommerziell: FLUX.1 dev, FLUX.2 klein 9B, Upscaler wie 4x-UltraSharp.
Neue Modelle nur nach Prüfung der Lizenz ergänzen.

## Sicherheit

- ComfyUI lauscht nur auf 127.0.0.1. Von aussen ist nur `server.py` erreichbar.
- Jede Anfrage braucht `Authorization: Bearer <token>`. Nur private Adressen (127.0.0.1, 192.168.x.x, 10.x.x.x) werden angenommen.
- Die Firewall-Regel (`-Firewall`) gilt nur für das lokale Subnetz.

## Erfahrungen (RTX 3060 12 GB, 16 GB RAM)

- PyTorch mit CUDA 13 (`cu130`): onnxruntime-gpu braucht CUDA 13, sonst läuft BiRefNet nur auf dem Prozessor.
- Fehlt die Visual C++ Runtime (`c10.dll` lädt nicht), legt `install.ps1` die von Microsoft signierten DLLs aus dem Paket `msvc-runtime` ohne Admin-Rechte neben PyTorch.
- `start.cmd` startet ComfyUI mit `--disable-pinned-memory` und `--vram-headroom 3.5`. Ohne diese Schalter stürzt ComfyUI bei 16 GB RAM ab, oder BiRefNet bekommt keinen Grafikspeicher.

## Schnittstelle

Alle Anfragen mit `Authorization: Bearer <token>`.

- `GET /health`: Grafikkarte, freier Grafikspeicher, welche Modelle bereit sind
- `POST /generate` JSON `{prompt, model: "klein"|"zimage"|"sdxl", width, height, remove_bg, reference?: [Base64-PNG, höchstens 4, nur klein], seed?, negative?, steps?, cfg?, anime?}` → PNG, Header `X-Seed`
- `POST /remove-bg` Bild roh → PNG mit Alpha
- `POST /upscale?scale=2|4[&anime=1]` Bild roh → PNG

Grössen über rund 1 Megapixel werden in Modellgrösse erzeugt und mit Real-ESRGAN hochskaliert (z. B. Hintergrund 2560x1440).
Lokale Modelle malen keinen transparenten Hintergrund: im Prompt „plain flat light grey background“ und `remove_bg: true`.
