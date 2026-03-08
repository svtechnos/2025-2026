# SVTVision — Setup & Run Instructions (Victus Laptop)

## 1. Clone the repo and switch to the deployment branch

```bash
git clone https://github.com/svtechnos/2025-2026.git
cd "2025-2026/Software/SVTVision/object_detection"
git checkout deploy/victus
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

## 3. Install dependencies

```bash
pip install -r requirements.txt
```

> `onnxruntime-gpu` will automatically use the NVIDIA GPU via CUDA.
> If CUDA is not available it falls back to CPU.

## 4. Run the server

```bash
python dashboard/server.py
```

Then open **http://localhost:5800** in a browser.

## 5. Connect the Arducam camera

Plug the AR0234 Arducam into a USB 3 port before starting the server.
If no camera is found, the server falls back to a simulated feed automatically.
Use the **Camera Device** buttons on the dashboard (Dev 0–3) to switch inputs.

---

## Notes

- **Detection model:** v2 is loaded by default at confidence threshold 0.60.
- **NetworkTables:** NT4 server starts automatically on port 5810.
  The roboRIO connects to this laptop's IP on that port.
- **Dashboard port:** 5800. Accessible from any device on the same network
  (e.g. driver station browser at `http://<this-laptop-ip>:5800`).
- **Debug overlay:** ON by default. Toggle with the Debug button on the dashboard.
