#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""add_film_texture.py —— 给静图段加"胶片质感 + 手持微抖"

对应剪映里的三样东西（但这里做的是可复现版本）：
  1. 手持微抖     —— 画面在画框内 1–2px 随机漂移，像有人举着机器
  2. 胶片划痕     —— 每帧随机竖线，亮度不一，偶尔整帧闪一下
  3. 颗粒         —— ffmpeg noise，亮度+色度高频噪声，随时间变化

为什么加这三样：静图"太干净"会显得像 PPT。老照片/老胶片本来就有
灰尘、划痕、颗粒和手的抖动。这三样齐了，画面就有"被拍下来"的年代感。

用法：
  python3 add_film_texture.py <视频或图> out.mp4 [--dur 3.1] \
      [--shake 2] [--scratch 1.0] [--grain 22]
"""
import argparse, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw

W, H = 1080, 1920

def scratch_layer(nf, outdir, amount=1.0):
    rng = np.random.default_rng(23)
    for f in range(nf):
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        n = int(rng.integers(3, 9) * amount)
        for _ in range(n):
            x = int(rng.uniform(0, W))
            w = int(rng.integers(1, 4))
            a = int(rng.uniform(40, 150))
            bright = rng.random() < 0.75
            col = (255, 255, 255, a) if bright else (0, 0, 0, a)
            y0 = int(rng.uniform(0, H // 3))
            y1 = y0 + int(rng.uniform(H // 3, H))
            d.line([(x, y0), (x + int(rng.integers(-2, 3)), y1)], fill=col, width=w)
        # 偶尔整帧微闪（模拟曝光不稳）
        if rng.random() < 0.06:
            d.rectangle([0, 0, W, H], fill=(255, 255, 255, int(rng.uniform(6, 14))))
        im.save(os.path.join(outdir, f's{f:03d}.png'))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--dur', type=float, default=3.1)
    ap.add_argument('--shake', type=float, default=2.0, help='抖动像素，2 自然，超 4 像地震')
    ap.add_argument('--scratch', type=float, default=1.0)
    ap.add_argument('--grain', type=int, default=22)
    a = ap.parse_args()

    nf = int(round(a.dur * 30))
    tmp = tempfile.mkdtemp(prefix='ft_')
    scratch_layer(nf, tmp, a.scratch)
    k = a.shake
    fc = (
        f"[0:v]scale={W+8}:{H+8}:force_original_aspect_ratio=increase,"
        f"crop={W+8}:{H+8},setsar=1,fps=30,noise=alls={a.grain}:allf=t+u[img];"
        f"color=c=black:s={W}x{H}:d={a.dur}:r=30[bg];"
        f"[bg][img]overlay=x='-4+{k}*sin(t*1.1)':y='-4+{k*0.8:.2f}*sin(t*0.77)':eval=frame[sh];"
        f"[1:v]format=rgba[sc];[sh][sc]overlay=0:0:format=auto[out]"
    )
    cmd = ['ffmpeg','-y','-loop','1','-i',a.src,'-framerate','30',
           '-i',os.path.join(tmp,'s%03d.png'),'-filter_complex',fc,
           '-map','[out]','-t',f'{a.dur}','-c:v','libx264','-crf','20',
           '-pix_fmt','yuv420p','-r','30',a.out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-1600:], file=sys.stderr); sys.exit(1)
    print(f"已输出 {a.out}｜抖动{a.shake}px｜颗粒{a.grain}｜划痕×{a.scratch}")

if __name__ == '__main__':
    main()
