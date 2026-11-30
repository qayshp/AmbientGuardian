"""Audit strongest detection boxes on the repository's public fixtures only.

No camera interface or image output. Coordinates are left, top, right, bottom in
the original fixture. This offline check distinguishes a positive Boolean from
localization of the actual person. It does not change the live observations.
"""
import argparse
from pathlib import Path
import runpy
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hub.nanodet import NanoDetDetector
from hub.detector import HogDetector


class AuditNetwork:
    """Use the live preprocessing and ask the pinned graph for its paired box heads."""
    def __init__(self, net):
        self.net = net

    def setInput(self, blob):
        self.net.setInput(blob)

    def forward(self, names):
        pairs = ("795", "817", "839")
        heads = self.net.forward(tuple(names) + pairs)
        self.classes = heads[:3]
        self.regressions = heads[3:]
        return self.classes


def strongest_box(net, width, height):
    best_score = 0.
    selected = None
    for stride, scores, regression in zip((8,16,32), net.classes, net.regressions):
        classes = scores.reshape(-1,80)
        candidates = np.flatnonzero(classes.argmax(axis=1) == 0)
        if not candidates.size:
            continue
        idx = candidates[np.argmax(classes[candidates,0])]
        score = float(classes[idx,0])
        if score <= best_score:
            continue
        best_score = score
        logits = regression.reshape(-1,4,8)[idx]
        weights = np.exp(logits-logits.max(axis=1,keepdims=True))
        dist = (weights/weights.sum(axis=1,keepdims=True)) @ np.arange(8) * stride
        r,c = divmod(int(idx),416//stride)
        cx,cy = c*stride+(stride-1)/2, r*stride+(stride-1)/2
        scale = 416/max(width,height)
        w,h = max(1,int(width*scale)),max(1,int(height*scale))
        pad_x,pad_y = (416-w)//2,(416-h)//2
        selected = tuple(round(np.clip((v-p)/factor,0,limit)) for v,p,factor,limit in (
            (cx-dist[0],pad_x,w/width,width),(cy-dist[1],pad_y,h/height,height),
            (cx+dist[2],pad_x,w/width,width),(cy+dist[3],pad_y,h/height,height)))
    return best_score, selected


def audit_cases():
    cases = runpy.run_path(str(ROOT/"tools"/"compare-scenes.py"))["cases"]
    yield from cases()
    seated = cv2.imread(str(ROOT/"tests"/"scenarios"/"seated.jpg"))
    face_mask = seated.copy()
    face_mask[111:170,258:314] = 100
    newspaper_mask = seated.copy()
    polygon = np.array([(218,124),(293,84),(354,173),(283,198)], dtype=np.int32)
    cv2.fillPoly(newspaper_mask,[polygon],(100,100,100))
    large_screen = cv2.imread(str(ROOT/"tests"/"scenarios"/"walker.jpg"))
    large_screen[45:285,40:360] = cv2.resize(seated,(320,240))
    for name,img in (("seated, newspaper portrait masked",face_mask),
                     ("seated, whole newspaper masked",newspaper_mask),
                     ("unoccupied scene, larger 320x240 inset",large_screen)):
        ok, data = cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,85])
        if not ok:
            raise RuntimeError("fixture encode failed")
        yield name,data.tobytes()


def write_figure(path, panels):
    # Two public photos with the observed boxes, no deployment inputs.
    bg, fg = (35,31,26), (244,246,244)
    canvas = np.full((504,1074,3),bg,np.uint8)
    color_hog, color_nano = (68,157,255), (186,226,69)
    def text(message,xy,scale=.63,color=fg):
        cv2.putText(canvas,message,xy,cv2.FONT_HERSHEY_SIMPLEX,scale,color,1,cv2.LINE_AA)
    text("Public fixture localization", (18,32), .9)
    text("HOG", (804,31), .63, color_hog)
    text("NanoDet", (899,31), .63, color_nano)
    for col,(name,title,caption) in enumerate((
            ("walk","Cross-device timing fixture","HOG fired on the background."),
            ("upright","Larger person in a second photograph","Both boxes cover the person."))):
        img,hog_box,nano_box = panels[name]
        h,w = img.shape[:2]
        x = 18+col*535
        y = 80
        text(title,(x,65))
        for box,color in ((hog_box,color_hog),(nano_box,color_nano)):
            if box is not None:
                x1,y1,x2,y2 = map(int,box)
                cv2.rectangle(img,(x1,y1),(x2,y2),color,2,cv2.LINE_AA)
        canvas[y:y+h,x:x+w]=img
        text(caption,(x,487),.64)
    if not cv2.imwrite(str(path),canvas):
        raise OSError("unable to write public figure")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure",type=Path,help="save annotated comparison of the two public walking photos")
    args = parser.parse_args()
    det = NanoDetDetector()
    net = AuditNetwork(det.net)
    det.net = net
    hog = HogDetector()
    panels = {}
    for name,jpeg in audit_cases():
        gray = cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_GRAYSCALE)
        try:
            positive,score,_ = det.analyze(jpeg)
        except ValueError:
            print(name, "unusable")
            continue
        h,w = gray.shape
        best,box = strongest_box(net,w,h)
        assert score is None or abs(score-best) < 1e-6
        ratio = min(1.,640/max(gray.shape))
        if ratio < 1:
            gray = cv2.resize(gray,None,fx=ratio,fy=ratio,interpolation=cv2.INTER_AREA)
        boxes,margins = hog.model.detectMultiScale(gray,0.,(8,8),(8,8),1.05,2,False)
        if len(boxes):
            x,y,bw,bh = boxes[int(np.argmax(margins))]
            hog_box = tuple(round(k/ratio) for k in (x,y,x+bw,y+bh))
        else:
            hog_box = None
        print(f"{name:38} {w}x{h}   NanoDet {best:.3f} {'above' if positive else 'below'} {box}   HOG {hog_box}")
        if args.figure and name in ("walk","upright"):
            img = cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR)
            panels[name] = (img,hog_box,box if positive else None)
    if args.figure:
        write_figure(args.figure,panels)


if __name__ == "__main__":
    main()
