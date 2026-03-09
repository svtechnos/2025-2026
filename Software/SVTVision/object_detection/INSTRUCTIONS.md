# SVTVision — Setup & Run Instructions (MS-R1, Debian)

## Primary method: install the .deb package (no git required)

### Step 1 — Build the package (run on the Mac)

```bash
cd "2025-2026/Software/SVTVision/object_detection/packaging"
bash build_deb.sh
# Produces: packaging/build/svtvision_1.0.0_amd64.deb
```

### Step 2 — Transfer to the MS-R1

Copy via USB drive or SCP:

```bash
scp packaging/build/svtvision_1.0.0_amd64.deb user@<ms-r1-ip>:~/
```

### Step 3 — Install on the MS-R1

```bash
sudo dpkg -i svtvision_1.0.0_amd64.deb
```

This will:
- Install all source files to `/opt/svtvision/`
- Create a Python virtual environment and run `pip install` (internet required once)
- Register and enable `svtvision.service` (auto-starts on boot)
- Add a `svtvision` command to `/usr/local/bin/`

### Step 4 — Copy the models

The model files are too large to bundle. Copy the `models/` folder to the MS-R1:

```bash
scp -r models/ user@<ms-r1-ip>:/opt/svtvision/models/
```

Or copy from a USB drive on the MS-R1:

```bash
sudo cp -r /media/usb/models /opt/svtvision/models
```

Expected layout:
```
/opt/svtvision/models/
├── instance segmentation/
│   ├── v1/
│   │   └── best.onnx
│   └── v2/
│       └── best (3).onnx
└── object detection/
    └── best.onnx
```

### Step 5 — Start the server

```bash
sudo systemctl start svtvision
```

Then open **http://localhost:5800** in a browser (or `http://<ms-r1-ip>:5800` from another device).

---

## Update / redeploy

Rebuild the .deb on the Mac after making code changes, then reinstall:

```bash
# On Mac
bash build_deb.sh
scp packaging/build/svtvision_1.0.0_amd64.deb user@<ms-r1-ip>:~/

# On MS-R1
sudo systemctl stop svtvision
sudo dpkg -i svtvision_1.0.0_amd64.deb
sudo systemctl start svtvision
```

---

## Other useful commands (on MS-R1)

```bash
sudo systemctl status svtvision       # check if running
sudo systemctl restart svtvision      # restart server
sudo journalctl -u svtvision -f       # live logs
svtvision                              # run manually in terminal (shows stdout)
```

---

## Prerequisites on the MS-R1 (one-time setup)

```bash
sudo apt update && sudo apt install -y python3 python3-pip python3-venv libgl1
```

Verify CUDA is available:
```bash
nvidia-smi
```

(Optional) Install TensorRT for ~3–5× faster inference:
```bash
pip install tensorrt
```

---

## Notes

- **Detection model:** v2 is loaded by default at confidence threshold 0.60.
- **Inference provider:** TensorRT (if installed) → CUDA → CPU. Check startup log for active provider.
- **NetworkTables:** NT4 server starts on port 5810 automatically. The roboRIO connects to this device's IP.
- **Dashboard port:** 5800.
- **Debug overlay:** ON by default. Toggle with the Debug button on the dashboard.
