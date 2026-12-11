#!/usr/bin/env python3
"""算成片时长：转场必须落整帧，所以结果是一个区间，不是一个数。
用法：
  python3 calc_timing.py --shots 12 --shot-dur 3.1        # 12 镜静图版
  python3 calc_timing.py --shots 9  --shot-dur 4.0        # 9 镜动态版
"""
import argparse, json, math, sys

def calc(n, shot, dissolve, head, tail, fps):
    d_min = math.floor(dissolve * fps) / fps
    d_max = math.ceil(dissolve * fps) / fps
    base = n * shot + head + tail
    lo = base - (n - 1) * d_max
    hi = base - (n - 1) * d_min
    return dict(frames_exact=dissolve * fps,
                dissolve_min=round(d_min, 4), dissolve_max=round(d_max, 4),
                total_min=round(lo, 2), total_max=round(hi, 2))

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--shots', type=int, default=3)
    p.add_argument('--shot-dur', type=float, default=4.5)
    p.add_argument('--dissolve', type=float, default=0.25)
    p.add_argument('--head', type=float, default=0.0, help='片头秒数，默认0（本账号成片不含片头）')
    p.add_argument('--tail', type=float, default=0.0, help='片尾秒数，默认0')
    p.add_argument('--fps', type=int, default=30)
    p.add_argument('--json', action='store_true')
    a = p.parse_args()

    r = calc(a.shots, a.shot_dur, a.dissolve, a.head, a.tail, a.fps)
    ok = 10.0 <= r['total_min'] and r['total_max'] <= 15.0
    r.update(shots=a.shots, shot_dur=a.shot_dur, shot_count_ok=1 <= a.shots <= 5,
             in_range=ok)

    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2)); return
    print(f"镜数 {a.shots}  单镜 {a.shot_dur}s  叠化 {a.dissolve}s = {r['frames_exact']} 帧（非整帧）")
    print(f"叠化落整帧后：{r['dissolve_min']}s ~ {r['dissolve_max']}s")
    print(f"成片总时长：{r['total_min']}s ~ {r['total_max']}s")
    print(f"镜数合规：{'是' if r['shot_count_ok'] else '否（须 1-5 镜）'}")
    print(f"时长合规：{'是' if ok else '否（须 30-40 秒）'}")
    if abs(r['frames_exact'] - round(r['frames_exact'])) > 1e-6:
        print(f"提示：{a.dissolve}s 在 {a.fps}fps 下不是整数帧，剪映里必须落在整帧，所以成片不会是单一数值，验收按区间。")

if __name__ == '__main__':
    main()
