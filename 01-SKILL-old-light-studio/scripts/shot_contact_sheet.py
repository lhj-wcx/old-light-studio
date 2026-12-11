#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shot_contact_sheet.py —— 生成"镜号对照表"，进剪映前一眼看清顺序

为什么要它：AI 出图文件名通常是一串乱码/时间戳，12 张图堆在文件夹里，
进剪映只能一张张点开猜"这是镜几"。对照表把 **镜号 + 景别 + 画面内容**
直接印在缩略图上，拖素材时照着顺序放就行。

用法：
  python3 shot_contact_sheet.py <图片目录> <输出.png> [--csv 分镜表.csv]

图片按文件名排序（s01.jpg … 或 01_xxx.jpg …）。
给了 --csv 就从分镜表读景别与画面描述；没给就只印镜号。
"""
import argparse, csv, os, re, sys

def natkey(f):
    """自然排序：1.jpg, 2.jpg … 12.jpg 按数字排，不按字典序"""
    return re.sub(r'\d+', lambda m: m.group().zfill(6), f.lower())

def load_desc(csv_path):
    out = {}
    with open(csv_path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            try:
                sid = int(str(r.get('shot','')).strip())
            except: continue
            out[sid] = (str(r.get('size','')).strip(), str(r.get('画面','')).strip())
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('imgdir'); ap.add_argument('out')
    ap.add_argument('--csv', default='')
    ap.add_argument('--cols', type=int, default=3)
    ap.add_argument('--cell', type=int, default=380, help='每格边长像素')
    a = ap.parse_args()

    from PIL import Image, ImageDraw, ImageFont
    raw = [f for f in os.listdir(a.imgdir)
           if f.lower().endswith(('.jpg','.jpeg','.png')) and not f.startswith('条')]
    imgs = sorted(raw, key=natkey)
    if not imgs:
        sys.exit("目录里没有图")
    imgs = imgs[:12]
    desc = load_desc(a.csv) if a.csv else {}

    F = '/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc'
    f_big = ImageFont.truetype(F, 34)
    f_sm  = ImageFont.truetype(F, 19)

    cols = a.cols
    rows = (len(imgs) + cols - 1) // cols
    cell = a.cell
    pad = 12
    lab_h = 66
    CW, CH = cell + pad*2, cell + lab_h + pad*2
    sheet = Image.new('RGB', (CW*cols, CH*rows), (18,18,18))
    d = ImageDraw.Draw(sheet)

    for i, name in enumerate(imgs):
        sid = i+1
        c, r = i % cols, i // cols
        x0, y0 = c*CW, r*CH
        im = Image.open(os.path.join(a.imgdir, name)).convert('RGB')
        im.thumbnail((cell, cell))
        px = x0 + pad + (cell-im.width)//2
        py = y0 + pad + lab_h + (cell-im.height)//2
        sheet.paste(im, (px, py))
        d.rectangle([x0+4, y0+4, x0+CW-4, y0+CH-4], outline=(70,70,70), width=2)
        size, txt = desc.get(sid, ('', ''))
        head = f"镜{sid:02d}" + (f" {size}" if size else "")
        d.text((x0+pad+4, y0+pad+8), head, font=f_big, fill=(255,214,140))
        if txt:
            t = txt if len(txt) <= 10 else txt[:9] + '…'
            d.text((x0+pad+4, y0+pad+46), t, font=f_sm, fill=(210,210,210))

    sheet.save(a.out)
    print(f"已输出 {a.out}｜{len(imgs)} 镜｜{cols}×{rows}")

if __name__ == '__main__':
    main()
