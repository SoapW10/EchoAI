"""
check_env.py — run this first whenever the app has problems.
Usage:  python check_env.py
"""
import sys
import os

print(f"Python:     {sys.version}")
print(f"Executable: {sys.executable}")

_VENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Scripts", "python.exe")
if os.path.abspath(sys.executable) != os.path.abspath(_VENV):
    print(f"WARNING: Not running from venv. Expected:\n  {_VENV}")
else:
    print("Venv:       OK")

errors = []

def check(label, fn):
    try:
        result = fn()
        print(f"{label}: {result}")
    except Exception as e:
        print(f"{label}: FAILED — {e}")
        errors.append(label)

check("torch",       lambda: __import__("torch").__version__)
check("torchvision", lambda: __import__("torchvision").__version__)
check("PyQt6",       lambda: __import__("PyQt6.QtCore", fromlist=["PYQT_VERSION_STR"]).PYQT_VERSION_STR)
check("cv2",         lambda: __import__("cv2").__version__)
check("numpy",       lambda: __import__("numpy").__version__)
check("pydicom",     lambda: __import__("pydicom").__version__)
check("SQLAlchemy",  lambda: __import__("sqlalchemy").__version__)
check("scipy",       lambda: __import__("scipy").__version__)
check("reportlab",   lambda: __import__("reportlab").__version__)
check("pyqtgraph",   lambda: __import__("pyqtgraph").__version__)

# Check torch actually works (not just importable)
try:
    import torch
    x = torch.zeros(1, 3, 32, 112, 112)
    print(f"torch tensor test: OK (shape {list(x.shape)})")
except Exception as e:
    print(f"torch tensor test: FAILED — {e}")
    errors.append("torch-tensor")

# Check weight files
weights_dir = r"C:\Users\zwang12\test\Echo\EchoNetDynamic"
for fname in ["deeplabv3_resnet50_random.pt", "r2plus1d_18_32_2_pretrained.pt"]:
    path = os.path.join(weights_dir, fname)
    status = "OK" if os.path.isfile(path) else "MISSING"
    print(f"Weight {fname}: {status}")

print()
if errors:
    print(f"PROBLEMS FOUND: {errors}")
    print("Fix these before running the app.")
else:
    print("All checks passed. Safe to run main.py.")
