# PulseLattice

Compact CPU / GPU / memory telemetry for Ubuntu. Use a floating card, or pin a wide strip to the taskbar — switch from the right-click menu.

![Pulse Lattice aesthetic](https://raw.githubusercontent.com/Xukun-Cia/PulseLattice/main/docs/pulse-lattice.png)

## Features

- Floating card (~268×176 at default size) or a wide taskbar strip
- Right-click to switch **悬浮窗口 / 任务栏**; the choice is saved
- Always-on-top in window mode (toggle from the menu)
- Right-click **设置**: window size, UI scale, refresh interval, light/dark theme (`~/.config/pulselattice/`)
- Drag with the left mouse button; close the card with the top-right ×
- NVIDIA GPU / VRAM via `nvidia-smi` (graceful fallback if missing)
- CPU and memory via `psutil`
- Pulse Lattice visual language: copper CPU / teal GPU, lattice mark (not a waveform)

## Install (deb)

```bash
curl -LO https://github.com/Xukun-Cia/PulseLattice/releases/download/v1.3.0/pulselattice_1.3.0_all.deb
sudo apt install ./pulselattice_1.3.0_all.deb
```

Then launch from the app menu, or:

```bash
pulselattice
```

If an older instance is still running, quit it from the right-click menu and start again.

## Run from source

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-cairo python3-psutil
cd PulseLattice
PYTHONPATH=. python3 -m pulselattice
```

## Build deb locally

```bash
./scripts/build-deb.sh
# artifact: dist/pulselattice_1.3.0_all.deb
```

## Requirements

- Ubuntu 22.04+ (GTK 3)
- NVIDIA driver / `nvidia-smi` for GPU panels
- A compositor is recommended for clean window edges

## License

MIT
