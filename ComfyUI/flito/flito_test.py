#!/usr/bin/env python3
"""Run ComfyUI-FLiTo on this Mac and check the Gaussian PLY.

Use the ComfyUI virtualenv. System Python does not have the matching torch.

    /Users/frank/ComfyUI/.venv/bin/python ComfyUI/flito/flito_test.py
    /Users/frank/ComfyUI/.venv/bin/python ComfyUI/flito/flito_test.py --direct
    /Users/frank/ComfyUI/.venv/bin/python ComfyUI/flito/flito_test.py --full

--direct runs the node package in-process (no server). The default submits the
example workflow to a local ComfyUI. --full also extracts a mesh and saves GLB.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

COMFY_PY = Path("/Users/frank/ComfyUI/.venv/bin/python")
COMFY_ROOT = Path("/Users/frank/ComfyUI-Installs/ComfyUI/ComfyUI")
BASE = Path("/Users/frank/ComfyUI")
NODE = BASE / "custom_nodes" / "ComfyUI-FLiTo"
EXAMPLE = NODE / "examples" / "flito-example.png"
INPUT_IMAGE = BASE / "input" / "flito-example.png"
LOG = BASE / "user" / "flito-comfyui.log"
PID = Path("/tmp/flito-comfyui.pid")


def die(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def check_env() -> None:
    if not COMFY_PY.exists():
        die(f"missing ComfyUI python: {COMFY_PY}")
    if Path(sys.executable).resolve() != COMFY_PY.resolve():
        die(f"run this with {COMFY_PY}, not {sys.executable}")
    if not (NODE / "flito.py").exists():
        die(f"missing custom node: {NODE}")
    if not EXAMPLE.exists():
        die(f"missing example image: {EXAMPLE}")
    import torch

    if not torch.backends.mps.is_available():
        die(f"MPS is not available in torch {torch.__version__}")
    missing = []
    for name in ("huggingface_hub", "onnxruntime", "scipy", "safetensors"):
        try:
            __import__(name)
        except Exception as exc:
            missing.append(f"{name} ({exc})")
    if missing:
        die("missing packages in the ComfyUI venv:\n  " + "\n  ".join(missing))
    print(f"env ok  python={sys.version.split()[0]}  torch={torch.__version__}  device=mps")


def ply_vertices(path: Path) -> int:
    blob = path.read_bytes()[:4096]
    if not blob.startswith(b"ply\n"):
        die(f"{path} is not a binary PLY")
    head = blob.split(b"end_header", 1)[0].decode("ascii", "replace")
    for line in head.splitlines():
        if line.startswith("element vertex "):
            count = int(line.split()[-1])
            if count < 1000 or path.stat().st_size < 1_000_000:
                die(f"PLY looks empty: vertices={count} bytes={path.stat().st_size}")
            return count
    die(f"{path} has no vertex element")
    return 0


def run_direct(seed: int) -> Path:
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    sys.path.insert(0, str(NODE))
    import torch
    from PIL import Image

    from flito import FLiTo
    from formats import write_ply
    from prepare import prepare_rgba

    image = Image.open(EXAMPLE).convert("RGBA")
    conditioned = prepare_rgba(image, True)
    print(f"conditioned {conditioned.shape} {conditioned.dtype}")
    device = torch.device("mps")
    model = FLiTo(device)
    try:
        started = time.time()
        points = model.generate(conditioned, seed)
    finally:
        del model
        torch.mps.empty_cache()
    out = BASE / "output" / "FLiTo"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "direct_splat.ply"
    write_ply(path, points)
    print(f"direct ply {path} vertices={ply_vertices(path)} seconds={time.time() - started:.1f}")
    return path


def http_json(method: str, url: str, payload: dict | None = None, timeout: float = 30, fatal: bool = True):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method)
    if payload is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if not fatal:
            return None
        die(f"{method} {url} -> {exc.code}\n{detail}")
    except Exception:
        if not fatal:
            return None
        raise
    return json.loads(body) if body else {}


def server_up(base: str) -> bool:
    return http_json("GET", f"{base}/system_stats", timeout=3, fatal=False) is not None


def node_loaded(base: str) -> bool:
    info = http_json("GET", f"{base}/object_info/FLiToSaveSplat", timeout=15, fatal=False)
    return bool(info) and "FLiToSaveSplat" in info


def start_server(port: int) -> None:
    if not COMFY_ROOT.joinpath("main.py").exists():
        die(f"missing ComfyUI checkout: {COMFY_ROOT}")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log = open(LOG, "ab", buffering=0)
    env = os.environ.copy()
    env["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [
            str(COMFY_PY),
            "-u",
            str(COMFY_ROOT / "main.py"),
            "--base-directory",
            str(BASE),
            "--listen",
            "127.0.0.1",
            "--port",
            str(port),
            "--disable-auto-launch",
        ],
        cwd=str(COMFY_ROOT),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    PID.write_text(str(proc.pid))
    print(f"started ComfyUI pid={proc.pid} port={port} log={LOG}")


def wait_ready(base: str, timeout: float) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server_up(base) and node_loaded(base):
            print(f"ComfyUI ready {base}")
            return
        time.sleep(1)
    tail = LOG.read_text(errors="replace")[-4000:] if LOG.exists() else ""
    die(f"ComfyUI did not load FLiToSaveSplat within {timeout:.0f}s\n{tail}")


def ensure_server(base: str, port: int) -> None:
    if server_up(base):
        if node_loaded(base):
            print(f"reusing ComfyUI {base}")
            return
        owned = PID.exists() and server_pid_matches()
        if not owned:
            die(
                "ComfyUI is already running without FLiToSaveSplat. "
                "Restart it so it reloads custom_nodes/ComfyUI-FLiTo."
            )
        print("restarting the FLiTo test server so it picks up the node")
        os.kill(int(PID.read_text().strip()), 15)
        for _ in range(30):
            if not server_up(base):
                break
            time.sleep(1)
    INPUT_IMAGE.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(EXAMPLE, INPUT_IMAGE)
    start_server(port)
    wait_ready(base, 180)


def server_pid_matches() -> bool:
    try:
        pid = int(PID.read_text().strip())
    except Exception:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def submit(base: str, full: bool, seed: int, sdf: bool = False) -> str:
    prompt = {
        "1": {"class_type": "LoadImage", "inputs": {"image": INPUT_IMAGE.name}},
        "2": {
            "class_type": "FLiToSaveSDFMesh" if sdf else "FLiToSaveSplat",
            "inputs": {
                "image": ["1", 0],
                "mask": ["1", 1],
                "seed": seed,
                "filename_prefix": "FLiTo/apple-sdf" if sdf else "FLiTo/splat",
                "remove_background": True,
            },
        },
    }
    if full or sdf:
        prompt["4"] = {"class_type": "File3DToSplat", "inputs": {"model_3d": ["2", 1]}}
        prompt["5"] = {
            "class_type": "SplatToMesh",
            "inputs": {
                "splat": ["4", 0],
                "resolution": 256,
                "kernel": 5,
                "smooth": 3,
                "level": 0.15,
                "min_component": 500,
                "min_opacity": 0.02,
                "color_sharpen": 2.0,
                "solid": True,
                "fill": 20.0,
            },
        }
        prompt["6"] = {"class_type": "MeshToFile3D", "inputs": {"mesh": ["5", 0]}}
        prompt["7"] = {
            "class_type": "Save3DAdvanced",
            "inputs": {
                "model_3d": ["6", 0],
                "filename_prefix": "FLiTo/mesh",
                "viewport_state": {},
                "width": 1024,
                "height": 1024,
            },
        }
    result = http_json("POST", f"{base}/prompt", {"prompt": prompt}, timeout=60)
    prompt_id = result.get("prompt_id")
    if not prompt_id:
        die(f"prompt rejected: {json.dumps(result)[:2000]}")
    print(f"queued {prompt_id} full={full} sdf={sdf}")
    return prompt_id


def wait_prompt(base: str, prompt_id: str, timeout: float) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        history = http_json("GET", f"{base}/history/{prompt_id}", timeout=30)
        item = history.get(prompt_id)
        if item:
            status = item.get("status") or {}
            state = status.get("status_str")
            if status.get("completed") or state in {"success", "error"}:
                if state == "error" or not status.get("completed", True):
                    die(f"prompt failed: {json.dumps(status)[:4000]}")
                return item
        time.sleep(2)
    die(f"prompt {prompt_id} timed out after {timeout:.0f}s. see {LOG}")
    return {}


def paths_from_history(item: dict) -> list[Path]:
    found = []
    for node in (item.get("outputs") or {}).values():
        for text in node.get("text") or []:
            path = Path(str(text))
            if path.suffix.lower() in {".ply", ".glb"} and path.exists():
                found.append(path)
        for key in ("3d", "model_3d", "files"):
            for entry in node.get(key) or []:
                name = entry.get("filename") if isinstance(entry, dict) else None
                if not name:
                    continue
                folder = BASE / "output" / entry.get("subfolder", "")
                path = folder / name
                if path.exists():
                    found.append(path)
    return found


def run_server(port: int, full: bool, seed: int, timeout: float, sdf: bool = False) -> None:
    base = f"http://127.0.0.1:{port}"
    INPUT_IMAGE.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(EXAMPLE, INPUT_IMAGE)
    ensure_server(base, port)
    prompt_id = submit(base, full, seed, sdf)
    started = time.time()
    item = wait_prompt(base, prompt_id, timeout)
    saved = paths_from_history(item)
    ply = next((path for path in saved if path.suffix.lower() == ".ply"), None)
    if ply is None:
        candidates = sorted((BASE / "output" / "FLiTo").glob("*.ply"), key=lambda p: p.stat().st_mtime)
        ply = candidates[-1] if candidates else None
    if ply is None:
        die(f"prompt finished but no PLY was recorded: {json.dumps(item.get('outputs', {}))[:2000]}")
    print(f"server ply {ply} vertices={ply_vertices(ply)} seconds={time.time() - started:.1f}")
    glbs = [path for path in saved if path.suffix.lower() == ".glb"]
    if (full or sdf) and not glbs:
        glb_candidates = sorted((BASE / "output").rglob("*.glb"), key=lambda p: p.stat().st_mtime)
        glbs = [path for path in glb_candidates if path.stat().st_mtime >= started - 1]
    if sdf and not glbs:
        die("Apple SDF prompt finished but no GLB was recorded")
    for path in glbs:
        if path.stat().st_size < 1000 or path.read_bytes()[:4] != b"glTF":
            die(f"GLB looks invalid: {path}")
        print(f"server glb {path} bytes={path.stat().st_size}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--direct", action="store_true", help="in-process inference, no ComfyUI server")
    parser.add_argument("--full", action="store_true", help="also run splat-to-mesh and save GLB")
    parser.add_argument("--sdf", action="store_true", help="run the Apple SDF workflow (native GLB plus splat mesh)")
    parser.add_argument("--port", type=int, default=8188)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--timeout", type=float, default=1200)
    args = parser.parse_args()
    check_env()
    if args.direct:
        run_direct(args.seed)
        return
    run_server(args.port, args.full, args.seed, args.timeout, args.sdf)


if __name__ == "__main__":
    main()
