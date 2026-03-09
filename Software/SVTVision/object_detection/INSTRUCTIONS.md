# SVTVision — Setup & Run Instructions (MS-R1, Debian)

## 1. Clone the repo and switch to the deployment branch

```bash
git clone https://github.com/svtechnos/2025-2026.git
cd "2025-2026/Software/SVTVision/object_detection"
git checkout deploy/msr1
```

## 2. Copy the models folder manually

The model files are too large for GitHub. Copy the `models/` folder from the Mac
(USB drive or network share) and place it here:

```
object_detection/
└── models/
    ├── instance segmentation/
    │   ├── v1/
    │   │   └── best.onnx
    │   └── v2/
    │       └── best (3).onnx
    └── object detection/
        └── best.onnx
```

## 3. Verify CUDA is available

```bash
nvidia-smi
```

If CUDA is not installed, follow the [NVIDIA CUDA Debian installation guide](https://developer.nvidia.com/cuda-downloads).

## 4. (Optional) Install TensorRT for maximum inference speed

TensorRT compiles the ONNX model specifically for the RTX 3050, giving ~3–5× speedup
over CUDA alone. The first run takes ~30–60 s to compile; subsequent runs use a cached
engine and start instantly.

```bash
pip install tensorrt
```

> If TensorRT is not installed, ONNX Runtime falls back to CUDA automatically.
> No code changes needed either way.

## 5. Install Python dependencies

```bash
pip install -r requirements.txt
```

## 6. Run the server

```bash
python dashboard/server.py
```

Then open **http://localhost:5800** in a browser.

## 7. Connect the AR0234 cameras

Plug all three AR0234 Arducams into USB 3 ports directly on the MS-R1 before starting.
- Front #1 → ball detection
- Front #2 + Back → AprilTag (handled separately)

If no camera is found, the server falls back to a simulated feed automatically.
Use the **Camera Device** buttons on the dashboard (Dev 0–3) to switch inputs.

---

## Notes

- **Detection model:** v2 is loaded by default at confidence threshold 0.60.
- **Inference provider:** TensorRT (if installed) → CUDA → CPU. Check startup log for active provider.
- **NetworkTables:** NT4 server starts automatically on port 5810.
  The roboRIO connects to this device's IP on that port.
- **Dashboard port:** 5800. Accessible from any device on the same network
  (e.g. driver station browser at `http://<ms-r1-ip>:5800`).
- **Debug overlay:** ON by default. Toggle with the Debug button on the dashboard.
