import argparse
from pathlib import Path

import cv2
import torch
from ultralytics import YOLO

W = r"C:\pothole_project\runs\pothole_v1\weights\best.pt"


def banner(img, present, total, current=None):
    color = (0, 0, 200) if present else (0, 120, 0)
    text = f"Pothole present: {'YES' if present else 'NO'} | Total: {total}"
    if current is not None:
        text += f" | In view: {current}"
    cv2.rectangle(img, (0, 0), (img.shape[1], 40), color, -1)
    cv2.putText(img, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)


p = argparse.ArgumentParser()
p.add_argument("source")
p.add_argument("--weights", default=W)
p.add_argument("--conf", type=float, default=0.4)
p.add_argument("--min-frames", type=int, default=3, help="frames a pothole must be seen before it is counted")
p.add_argument("--no-show", action="store_true")
a = p.parse_args()

dev = 0 if torch.cuda.is_available() else "cpu"
model = YOLO(a.weights)
src = Path(a.source)
if not src.exists():
    raise SystemExit(f"File not found: {src}")
Path("results").mkdir(exist_ok=True)

# ---------------- PHOTO ----------------
if src.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
    img = cv2.imread(str(src))
    r = model.predict(img, conf=a.conf, device=dev, verbose=False)[0]
    n = len(r.boxes)
    print("=" * 40)
    print("Image          :", src.name)
    print("Pothole present:", "YES" if n else "NO")
    print("Pothole count  :", n)
    for i, b in enumerate(r.boxes, 1):
        print(f"  #{i}: confidence {float(b.conf[0]):.2f}")
    print("=" * 40)
    out = r.plot()
    banner(out, n > 0, n)
    cv2.imwrite(f"results/count_{src.name}", out)
    print("Saved: results/count_" + src.name)
    if not a.no_show:
        cv2.imshow("Pothole count (press any key)", out)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    raise SystemExit

# ---------------- VIDEO ----------------
cap = cv2.VideoCapture(str(src))
if not cap.isOpened():
    raise SystemExit("Could not open video")
w, h = int(cap.get(3)), int(cap.get(4))
out_path = f"results/count_{src.stem}.mp4"
wr = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), cap.get(5) or 25, (w, h))

frames = max_view = 0
seen = {}          # tracking ID -> number of frames it has appeared in
confirmed = set()  # IDs counted as real, separate potholes

while True:
    ok, f = cap.read()
    if not ok:
        break
    frames += 1

    r = model.track(f, persist=True, conf=a.conf, device=dev,
                    tracker="bytetrack.yaml", verbose=False)[0]
    ids = r.boxes.id.int().tolist() if r.boxes.id is not None else []
    for i in ids:
        seen[i] = seen.get(i, 0) + 1
        if seen[i] >= a.min_frames and i not in confirmed:
            confirmed.add(i)
            print(f"Frame {frames}: NEW pothole counted (ID {i}). Total = {len(confirmed)}")

    total = len(confirmed)
    present = total > 0        # once YES, it stays YES
    current = len(r.boxes)
    max_view = max(max_view, current)

    out = r.plot()
    banner(out, present, total, current)
    wr.write(out)
    if not a.no_show:
        cv2.imshow("Pothole count (q = quit)", out)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

cap.release()
wr.release()
cv2.destroyAllWindows()
print("=" * 40)
print("Video                     :", src.name)
print("Frames processed          :", frames)
print("Pothole present in video  :", "YES" if confirmed else "NO")
print("Total potholes counted    :", len(confirmed))
print("Most potholes in one frame:", max_view)
print("=" * 40)
print("Saved video:", out_path)
