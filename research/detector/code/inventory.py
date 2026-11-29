import json,glob,os,re,numpy as np
T="/data/WallDance/application/tests"; P="/data/WallDance/projects"
ORDER=re.findall(r'"(jeudi0809_[^"]+)"',open(f"{T}/truth_score.py").read().split("ORDER =")[1].split("]")[0])
print("TAKES stem | project | frames(truth) | wh | avi bytes | present")
for s in ORDER:
    proj,take=s.split("__"); z=np.load(f"{T}/truth0810/{s}.npz",allow_pickle=True)
    n=f"{int(z['frames'])}fr {tuple(int(v) for v in z['size'])} H={float(z['h_take']):.0f}"
    f=f"{P}/{proj}/recordings/{take}.avi"; sz=os.path.getsize(f) if os.path.exists(f) else None
    print(s,"|",n,"|",f"{sz/1e9:.1f}GB" if sz else "MISSING")
print("\nSCENARIOS name | project slot start frames N tags | recording")
for f in sorted(glob.glob(f"{T}/scenarios/*.json")):
    d=json.load(open(f)); rf=d.get("recording_fingerprint") or {}
    rec=glob.glob(f"{P}/{d['project']}/recordings/{rf.get('file')}") if rf.get('file') else glob.glob(f"{P}/{d['project']}/recordings/slot_{d['slot']}_*.avi")
    exp=d["expected_count"]; exp=exp if isinstance(exp,int) else "per-range"
    print(os.path.basename(f)[:-5],"|",d["project"],d["slot"],d["start"],d["frames"],"N=",exp,d.get("tags"),"| fp",rf.get("file"),rf.get("frames"),"| present" if rec else "| MISSING")
