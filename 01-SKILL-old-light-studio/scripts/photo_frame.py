#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""photo_frame.py —— 把画面做成"一张实体老照片"（相纸白边+投影+被拿在手里）

为什么要这个：账号叫「旧光相馆」，但全屏画面是电影语言，不是相馆语言。
做成一张有白边的相纸、下面有手写日期、边缘有投影、在手里轻轻晃，
观众理解的是"我在翻一张老照片"，不是"我在看一个视频"。

物理细节（决定真假）：
  · 相纸白边下宽上窄      —— 老相纸留白是为了写字
  · 投影偏移朝一个方向     —— 光源一致
  · 摆动幅度 <1°           —— 手拿着看，不是晃
  · 相纸不是纯白，偏暖     —— 放久了会泛黄
  · 偶尔一帧轻微提亮       —— 像反光扫过

用法：
  python3 photo_frame.py <图> out.mp4 [--dur 3.1] [--date "九八·冬"] [--tilt 0.6]
"""
import argparse, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FONT = '/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc'

def build_photo(src, date_txt):
    """图 → 带白边的相纸（RGBA）"""
    im = Image.open(src).convert('RGB')
    # 相纸内画幅：占画布 84% 高
    ph_h = int(H * 0.70)
    ph_w = int(ph_h * im.width / im.height)
    if ph_w > int(W * 0.80):
        ph_w = int(W * 0.80); ph_h = int(ph_w * im.height / im.width)
    inner = im.resize((ph_w, ph_h), Image.LANCZOS)
    # 白边：左右上 30，下 78（留写日期）
    pad_l = pad_r = pad_t = 30
    pad_b = 78
    cw, ch = ph_w + pad_l + pad_r, ph_h + pad_t + pad_b
    paper = Image.new('RGB', (cw, ch), (238, 231, 214))   # 偏暖的相纸白
    paper.paste(inner, (pad_l, pad_t))
    # 纸纹：极轻的噪点
    rng = np.random.default_rng(5)
    n = (rng.normal(0, 3, (ch, cw, 1)).repeat(3, 2)).astype(np.int16)
    arr = np.clip(np.asarray(paper, np.int16) + n, 0, 255).astype(np.uint8)
    paper = Image.fromarray(arr)
    # 手写日期
    if date_txt:
        d = ImageDraw.Draw(paper)
        f = ImageFont.truetype(FONT, 34)
        tw = d.textlength(date_txt, font=f)
        d.text((cw - pad_r - tw - 6, ch - pad_b + 18), date_txt,
               font=f, fill=(96, 74, 52))
    return paper

def make_table(w, h):
    """老木桌：暖棕底 + 横纹 + 噪点 + 中心亮四周暗"""
    rng = np.random.default_rng(3)
    yy = np.arange(h)[:, None]
    base = np.zeros((h, w, 3), np.float64)
    wood = 46 + 10 * np.sin(yy * 0.9) + 4 * np.sin(yy * 3.1 + 1.2) + 2 * np.sin(yy * 7.7)
    base[..., 0] = wood * 1.28; base[..., 1] = wood * 1.02; base[..., 2] = wood * 0.84
    xx, yyv = np.meshgrid(np.arange(w), np.arange(h))
    r = np.sqrt(((xx - w/2)/(w/2))**2 + ((yyv - h/2)/(h/2))**2)
    vig = np.clip(1.0 - 0.85 * np.clip(r - 0.45, 0, None)**1.4, 0.25, 1.0)
    base *= vig[..., None]
    base += rng.normal(0, 5, (h, w, 3))
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))

def frame_at(paper, canvas_w, canvas_h, ang, dx, dy, table=None):
    """把相纸按角度/位移放到画布上（含投影）"""
    pw, ph = paper.size
    # 投影：比相纸略大、模糊
    shadow = Image.new('RGBA', (pw + 90, ph + 90), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rectangle([45, 45, 45 + pw, 45 + ph], fill=(14, 9, 6, 165))
    shadow = shadow.filter(ImageFilter.GaussianBlur(30))
    rotated_shadow = shadow.rotate(ang, expand=False, resample=Image.BICUBIC)
    pr = paper.convert('RGBA').rotate(ang, expand=False, resample=Image.BICUBIC)
    canvas = table.copy() if table is not None else Image.new('RGB', (canvas_w, canvas_h), (34, 30, 27))
    canvas.paste(rotated_shadow, (int(canvas_w/2 - rotated_shadow.width/2 + dx + 10),
                                 int(canvas_h/2 - rotated_shadow.height/2 + dy + 14)),
                 rotated_shadow)
    canvas.paste(pr, (int(canvas_w/2 - pr.width/2 + dx),
                      int(canvas_h/2 - pr.height/2 + dy)), pr)
    return canvas

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('img'); ap.add_argument('out')
    ap.add_argument('--dur', type=float, default=3.1)
    ap.add_argument('--date', default='九八·冬')
    ap.add_argument('--tilt', type=float, default=1.2, help='摆动幅度（度），≤2')
    ap.add_argument('--grain', type=int, default=22)
    a = ap.parse_args()
    nf = int(round(a.dur * 30))
    paper = build_photo(a.img, a.date)
    table = make_table(W, H)
    tmp = tempfile.mkdtemp(prefix='pf_')
    rng = np.random.default_rng(9)
    for f in range(nf):
        t = f / 30.0
        ang = a.tilt * np.sin(t * 0.9 + 1.1)          # 缓慢摆
        dx = 1.6 * np.sin(t * 0.63)
        dy = 1.2 * np.sin(t * 0.85 + 0.4)
        img = frame_at(paper, W, H, ang, dx, dy, table)
        if rng.random() < 0.05:                        # 偶尔反光扫过
            img = Image.fromarray(np.clip(np.asarray(img, np.int16) + 14, 0, 255).astype(np.uint8))
        img.save(os.path.join(tmp, f'p{f:03d}.png'))
    fc = f"noise=alls={a.grain}:allf=t+u"
    cmd = ['ffmpeg','-y','-framerate','30','-i',os.path.join(tmp,'p%03d.png'),
           '-vf',fc,'-t',f'{a.dur}','-c:v','libx264','-crf','20',
           '-pix_fmt','yuv420p','-r','30',a.out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-1400:], file=sys.stderr); sys.exit(1)
    print(f"已输出 {a.out}｜相纸 {paper.size[0]}x{paper.size[1]}｜摆动±{a.tilt}°｜日期「{a.date}」")

if __name__ == '__main__':
    main()
