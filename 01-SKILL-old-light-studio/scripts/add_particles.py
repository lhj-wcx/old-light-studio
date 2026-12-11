#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""加粒子层（飘雪/浮尘/烟）——不花钱，不用视频额度

原理：粒子是连续下落+摆动，有方向和速度，观众看到"天在下雪"，
不是"某个像素在挪"。比 1-2px 微动强得多。

物理：雪花在暗背景显白点，在亮背景几乎看不见。
所以用"白色+半透明"直接叠加，亮区自然淡出、暗区自然显出。
不要用 screen/发光混合，那样雪地会成白雾。

用法：
  python3 add_particles.py <图> out.mp4 --kind snow --dur 3.1 --density 1.0
"""
import argparse, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw

W, H = 1080, 1920

def make_layer(nf, kind, density, scl, outdir):
    rng = np.random.default_rng(11)
    N = int({'snow': 380, 'dust': 260, 'smoke': 90}[kind] * density)
    # 三层深度：近/中/远
    depth = rng.choice([0, 1, 2], size=N, p=[0.18, 0.42, 0.40])
    y0 = rng.uniform(-100, H, N)
    x0 = rng.uniform(0, W, N)
    base_r = np.array([[2, 1, 1][d] for d in depth], float) * scl
    r = np.maximum(1, base_r * rng.uniform(0.7, 1.8, N))
    if kind == 'snow':
        vy = np.array([[150, 90, 55][d] for d in depth], float) * rng.uniform(0.85, 1.15, N)
        amp = np.array([[28, 16, 9][d] for d in depth], float)
        freq = 0.7
    elif kind == 'dust':
        vy = np.array([[-22, -14, -8][d] for d in depth], float) * rng.uniform(0.8, 1.2, N)
        amp = np.array([[20, 13, 8][d] for d in depth], float)
        freq = 1.1
    else:  # smoke 向上飘、横向拉伸
        vy = np.array([[-70, -45, -28][d] for d in depth], float) * rng.uniform(0.8, 1.2, N)
        amp = np.array([[36, 22, 13][d] for d in depth], float)
        freq = 0.45
    ph = rng.uniform(0, 6.283, N)
    alpha = np.array([[210, 150, 100][d] for d in depth], float) * rng.uniform(0.6, 1.0, N)

    paths = []
    for f in range(nf):
        t = f / 30.0
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        y = (y0 + vy * t) % (H + 160) - 80
        x = (x0 + amp * np.sin(ph + t * freq * 6.283)) % W
        for i in range(N):
            rr = r[i]
            a = int(alpha[i])
            if kind == 'smoke':
                # 烟用横向椭圆、中心更淡
                d.ellipse([x[i]-rr*2.2, y[i]-rr, x[i]+rr*2.2, y[i]+rr],
                          fill=(255, 255, 255, a // 3))
            else:
                d.ellipse([x[i]-rr, y[i]-rr, x[i]+rr, y[i]+rr],
                          fill=(255, 255, 255, a))
        p = os.path.join(outdir, f'f{f:03d}.png')
        im.save(p); paths.append(p)
    return paths

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('img'); ap.add_argument('out')
    ap.add_argument('--kind', default='snow', choices=['snow','dust','smoke'])
    ap.add_argument('--dur', type=float, default=3.1)
    ap.add_argument('--density', type=float, default=1.0)
    ap.add_argument('--size', type=float, default=1.0)
    a = ap.parse_args()
    nf = int(round(a.dur * 30))
    tmp = tempfile.mkdtemp(prefix='pt_')
    paths = make_layer(nf, a.kind, a.density, a.size, tmp)
    fc = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"setsar=1,fps=30[bg];[1:v]format=rgba[pt];[bg][pt]overlay=0:0:format=auto[out]")
    cmd = ['ffmpeg','-y','-loop','1','-i',a.img,
           '-framerate','30','-i',os.path.join(tmp,'f%03d.png'),
           '-filter_complex', fc,'-map','[out]','-t',f'{a.dur}',
           '-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-r','30', a.out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-1500:], file=sys.stderr); sys.exit(1)
    print(f"已输出 {a.out}｜{a.kind}｜{nf}帧｜{a.dur}s")

if __name__ == '__main__':
    main()
