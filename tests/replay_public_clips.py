"""Replay public, independently annotated CAVIAR recordings at a fixed cadence."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import sys
import tarfile
import urllib.request
import xml.etree.ElementTree as ET

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hub.detector import HogDetector
from hub.nanodet import NanoDetDetector

# EC Funded CAVIAR project/IST 2001 37540. Source page specifies CC BY-SA.
BASE = "https://homepages.inf.ed.ac.uk/rbf/"
CLIPS = {
    "group": (
        "CAVIARDATA1/Meet_WalkTogether1/", "Meet_WalkTogether1",
        "Meet_WalkTogether1_jpg.tar.gz","702fa966dbd680ad205b70d18a1122548bf18140426f450e8885251d65195b05",
        "mwt1gt.xml","cb8cdb35b04c590503e25a5ef3b9fb96eedb90a9e3af3208caa3cbc35ae63092"),
    "seated": (
        "CAVIARDATA1/Rest_InChair/","Rest_InChair",
        "Rest_InChair_jpg.tar.gz","da031a1411d54ed8d1d6efa2d3d10262920337c7ca232a73e80d8f6b6143638f",
        "ricgt.xml","15be1e83afe70162e6a2e14464918c5e267e3b12d9d6463eaa0f57a10d8be96f"),
    "shop": (
        "CAVIARDATA2/OneLeaveShopReenter1front/","OneLeaveShopReenter1front",
        "OneLeaveShopReenter1front.tar.gz","fbd0989fa56a77393c62b74b31157b14e6cde3e712472ff33efdb35ee5f5c4fd",
        "folsr1gt.xml","55dd99703a33b7d0754ec9e1a105af564b8d7c9db31171a2bf92ad927da5d722"),
}


def verified_file(directory, url, digest, fetch):
    result = directory / url.rsplit("/",1)[1]
    if not result.exists():
        if not fetch:
            raise FileNotFoundError("Run with --fetch once to cache the public fixtures")
        directory.mkdir(parents=True,exist_ok=True)
        temp = result.with_suffix(result.suffix+".download")
        try:
            with urllib.request.urlopen(url,timeout=30) as src, temp.open("wb") as dest:
                shutil.copyfileobj(src,dest)
            with temp.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest() != digest:
                    raise ValueError("unexpected upstream checksum")
            temp.replace(result)
        finally:
            temp.unlink(missing_ok=True)
    with result.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest() != digest:
            raise ValueError("cached public fixture checksum mismatch")
    return result


def chair_roi_results(jpeg, detector):
    image = cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR)
    results = []
    for side in (192,96,64,40):
        x,y = max(0,52-side//2),max(0,114-side//2)
        crop = image[y:y+side,x:x+side]
        ok, encoded = cv2.imencode(".jpg",crop,[cv2.IMWRITE_JPEG_QUALITY,95])
        if not ok:
            raise RuntimeError("ROI encode failed")
        visible,_,_ = detector.analyze(encoded.tobytes())
        results.append(f"{side}px={int(visible)}")
    return "  NanoDet chair ROI " + " ".join(results)


def replay(alias, cache, fetch, every, start, limit, chair_roi):
    path,prefix,movie,mhash,labels,lhash = CLIPS[alias]
    seq = verified_file(cache,BASE+path+movie,mhash,fetch)
    truth = verified_file(cache,BASE+path+labels,lhash,fetch)
    annotations = {int(f.attrib["number"]):f for f in ET.parse(truth).getroot().findall("frame")}
    hog, nano = HogDetector(), NanoDetDetector()
    matcher = re.compile(re.escape(prefix) + r"(\d+)\.jpg")
    with tarfile.open(seq,"r:gz") as archive:
        frames = {}
        for member in archive:
            match = matcher.fullmatch(Path(member.name).name)
            if member.isfile() and match and 0 < member.size <= 2_097_152:
                index = int(match[1])
                if index >= start and (index-start)%every == 0:
                    frames[index] = member
        indices = sorted(frames)
        if not indices:
            raise ValueError("no selected frames")
        for index in indices[:limit or None]:
            with archive.extractfile(frames[index]) as stream:
                jpeg = stream.read()
            objects = annotations[index].findall("objectlist/object")
            sizes = [f'{b.attrib["w"]}x{b.attrib["h"]}' for o in objects if (b := o.find("box")) is not None]
            n = nano.analyze(jpeg)[0]
            h = hog.analyze(jpeg)[0]
            roi = chair_roi_results(jpeg,nano) if chair_roi else ""
            print(f"{alias:<7} t={index/25:6.2f}s  frame={index:4}  annotated={len(objects)}  "
                  f"NanoDet={int(n)} HOG={int(h)}  annotated_box_pixels={','.join(sizes) or '-'}{roi}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=ROOT/"runs"/"caviar")
    parser.add_argument("--fetch",action="store_true",help="download only the pinned public fixtures")
    parser.add_argument("--clip",choices=CLIPS,action="append",help="repeat to select specific public recordings")
    parser.add_argument("--start-frame",type=int,default=0)
    parser.add_argument("--every-frames",type=int,default=50,help="25-fps originals; 50 frames is 2 seconds")
    parser.add_argument("--limit",type=int,default=0,help="zero processes all selected frames")
    parser.add_argument("--chair-roi",action="store_true",help="also analyze four post-hoc chair crops in Rest_InChair")
    args = parser.parse_args()
    if args.start_frame < 0 or args.every_frames < 1 or args.limit < 0:
        parser.error("invalid frame selection")
    clips = args.clip or (["seated"] if args.chair_roi else CLIPS)
    if args.chair_roi and any(clip != "seated" for clip in clips):
        parser.error("chair crops apply only to the seated recording")
    for clip in clips:
        replay(clip,args.cache,args.fetch,args.every_frames,args.start_frame,args.limit,args.chair_roi)
