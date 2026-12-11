#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""local_motion.py —— 单张静图 → 带"局部蒙版微动"的视频段

这是 V2 工艺的 ffmpeg 可执行版：只让画面上一小块（1/6 画幅以内）产生
1–2 像素的连续位移，其余全部静止。和全局缩放不同——整张图一起放大时，
所有东西同比例动，等于没动；只有一小块动，大脑才会立刻锁定那里"有活物"。

工艺按引擎10 执行，不是正弦往返：
    0 → delay 秒      完全静止
    delay → delay+dur  单向推进 shift 像素（不回头）
    delay+dur 之后     停住不动

用法：
  python3 local_motion.py <图> <输出.mp4> --region 0.5,0.72,0.28,0.10 \
      [--delay 0] [--dur 2.0] [--shot-dur 3.1] [--shift 2] [--dir x]

  --region cx,cy,w,h   微动块中心与宽高，用 0–1 比例（相对画面）
  --dir x|y|xy         位移方向
  --shift              位移像素数，按工艺不该超过 2

注意：选块要选"本来就会动的东西"——草、雪粒、枝条、衣角、浮尘、光斑、
烟、火苗、手、发丝。别选墙、石头、地面、门板本体。
"""
import argparse, os, subprocess, sys

W, H = 1080, 1920

def sh(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-1500:], file=sys.stderr); sys.exit(1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('img'); ap.add_argument('out')
    ap.add_argument('--region', required=True, help='cx,cy,w,h 比例')
    ap.add_argument('--delay', type=float, default=0.0, help='静止多久后开始动')
    ap.add_argument('--dur', type=float, default=2.0, help='推进用多久')
    ap.add_argument('--shot-dur', type=float, default=3.1)
    ap.add_argument('--shift', type=float, default=2.0, help='位移像素，≤2')
    ap.add_argument('--dir', default='x', choices=['x','y','xy'])
    ap.add_argument('--fps', type=int, default=30)
    a = ap.parse_args()

    if a.shift > 3:
        sys.exit(f"shift {a.shift} 超过 3px，按工艺会假（像贴纸在滑）")
    cx, cy, ww, hh = [float(v) for v in a.region.split(',')]
    bw, bh = int(W*ww), int(H*hh)
    bx, by = int(W*cx - bw/2), int(H*cy - bh/2)
    if ww > 0.33 or hh > 0.33:
        print(f"警告：块占 {ww*100:.0f}%×{hh*100:.0f}%，超过 1/3 画幅就不算局部微动了", file=sys.stderr)

    # 单向推进：p 从 0 到 1 后锁死
    p = f"min(max((t-{a.delay})/{a.dur},0),1)"
    dx = f"{a.shift}*{p}" if a.dir in ('x','xy') else "0"
    dy = f"{a.shift}*{p}" if a.dir in ('y','xy') else "0"
    feather = min(bw, bh)//6

    fc = (
        f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,split=2[bg][src];"
        f"[src]crop={bw}:{bh}:{bx}:{by},format=rgba,"
        f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*min(1,min(min(X,W-X)/{feather},min(Y,H-Y)/{feather}))'[blk];"
        f"[bg][blk]overlay=x='{bx}+{dx}':y='{by}+{dy}':eval=frame[out]"
    )
    sh(['ffmpeg','-y','-loop','1','-i',a.img,'-filter_complex',fc,'-map','[out]',
        '-t',f'{a.shot_dur}','-r',str(a.fps),'-c:v','libx264','-crf','18',
        '-pix_fmt','yuv420p',a.out])
    print(f"已输出 {a.out}")
    print(f"微动块 {bw}x{bh} @ ({bx},{by})｜羽化 {feather}px｜{a.delay}s 静止 → {a.dur}s 单向 {a.shift}px（{a.dir}）")

if __name__ == '__main__':
    main()
