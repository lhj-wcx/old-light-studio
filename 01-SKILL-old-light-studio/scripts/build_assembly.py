#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12 张静图 → 35.75 秒节奏预演片（ffmpeg 版）

在进剪映实做之前先合一条"节奏样片"，确认时长/叠化/缩放交替对不对、闷不闷。

这不是最终成片。最终成片必须在剪映实做：蒙版局部微动、调节层局部压光、
胶片颗粒层、三层音轨都靠剪映。本脚本只做：
  · 100↔104 缩放交替（缓入缓出）
  · 相邻镜 0.25 秒叠化
  · 硬拼片头片尾（不做 0.15/0.40 的叠化）
  · --local 指定的镜，改做**局部蒙版微动**（一块 1–2px 单向推进），
    其余保持静止——这才接近 V2 的真实工艺

用法：
  python3 build_assembly.py <图片目录> <输出.mp4> [--shot-dur 3.1] [--fade 0.25]
  python3 build_assembly.py <图片目录> <输出.mp4> --local "3:0.5,0.76,0.30,0.10;7:0.5,0.42,0.26,0.14"

  --local 格式：镜号:中心x,中心y,宽,高;镜号:...（比例 0–1）
  一条片子按引擎10 最多 3 条微动轨道，也就是最多给 3 个镜号。

  --snow / --dust / --smoke  给每镜叠一层会自己动的粒子（不花钱、不用视频额度）
  这条比全局缩放有效得多：粒子连续下落+摆动，观众看到"天在下雪"。
"""
import argparse, os, re, subprocess, sys, tempfile

def natkey(f):
    return re.sub(r'\d+', lambda m: m.group().zfill(6), f.lower())

def collect(d):
    fs = sorted([f for f in os.listdir(d) if f.lower().endswith(('.jpg','.jpeg','.png'))], key=natkey)
    fs = [f for f in fs if not f.startswith('条1-封面')]
    return [os.path.join(d,f) for f in fs]

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-1800:], file=sys.stderr); sys.exit(1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('imgdir'); ap.add_argument('out')
    ap.add_argument('--shot-dur', type=float, default=3.1)
    ap.add_argument('--fade', type=float, default=0.25)
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--local', default='', help='镜号:cx,cy,w,h;镜号:...')
    ap.add_argument('--snow', action='store_true', help='叠飘雪粒子层')
    ap.add_argument('--dust', action='store_true', help='叠浮尘粒子层')
    ap.add_argument('--smoke', action='store_true', help='叠烟粒子层')
    ap.add_argument('--w', type=int, default=1080)
    ap.add_argument('--h', type=int, default=1920)
    a = ap.parse_args()

    imgs = collect(a.imgdir)
    n = len(imgs)
    if not 10 <= n <= 12:
        sys.exit(f"镜数 {n} 不在 10–12 范围")
    frames = int(round(a.shot_dur * a.fps))
    # 放大 4% 用 frames 平分：每帧 0.04/frames
    step = 0.04 / frames

    plan = {}
    if a.local:
        for item in a.local.split(';'):
            item = item.strip()
            if not item: continue
            k, v = item.split(':')
            plan[int(k)] = [float(x) for x in v.split(',')]
        if len(plan) > 3:
            sys.exit(f"微动轨道 {len(plan)} 条，超过 3 条上限")

    tmp = tempfile.mkdtemp(prefix='asm_')
    segs = []
    for i, img in enumerate(imgs):
        out = os.path.join(tmp, f'p{i:02d}.mp4')
        up = (i % 2 == 0)          # 偶数镜放大 100→104，奇数镜缩小 104→100
        z = f"min(zoom+{step:.6f},1.04)" if up else f"max(1.04-{step:.6f}*on,1.0)"
        if (i+1) in plan:
            # 局部蒙版微动：一块在动，其余全静止
            cx, cy, ww, hh = plan[i+1]
            bw, bh = int(a.w*ww), int(a.h*hh)
            bx, by = int(a.w*cx - bw/2), int(a.h*cy - bh/2)
            fe = min(bw, bh)//6
            # 0 → 0.8s 静止，0.8s → 2.6s 单向推 2px，之后停
            pp = "min(max((t-0.8)/1.8,0),1)"
            fc = (f"[0:v]scale={a.w}:{a.h}:force_original_aspect_ratio=increase,"
                  f"crop={a.w}:{a.h},setsar=1,split=2[bg][src];"
                  f"[src]crop={bw}:{bh}:{bx}:{by},format=rgba,"
                  f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                  f"a='255*min(1,min(min(X,W-X)/{fe},min(Y,H-Y)/{fe}))'[blk];"
                  f"[bg][blk]overlay=x='{bx}+2.0*{pp}':y='{by}':eval=frame[out]")
            run(['ffmpeg','-y','-loop','1','-i',img,'-filter_complex',fc,
                 '-map','[out]','-t',f'{a.shot_dur}','-c:v','libx264',
                 '-crf','20','-pix_fmt','yuv420p','-r',str(a.fps), out])
            print(f"  镜{i+1} 局部微动 {bw}x{bh}@({bx},{by}) 羽化{fe}px")
        else:
            vf = (f"scale={a.w*2}:{a.h*2}:force_original_aspect_ratio=increase,"
                  f"crop={a.w*2}:{a.h*2},"
                  f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                  f"d={frames}:s={a.w}x{a.h}:fps={a.fps}")
            run(['ffmpeg','-y','-loop','1','-i',img,'-t',f'{a.shot_dur}',
                 '-vf',vf,'-c:v','libx264','-crf','20','-pix_fmt','yuv420p',
                 '-r',str(a.fps), out])
        segs.append(out)

    # 粒子层：生成一次，各段复用（每段偏移不同，避免看上去重复）
    kind = 'snow' if a.snow else ('dust' if a.dust else ('smoke' if a.smoke else None))
    if kind:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from add_particles import make_layer
        pdir = os.path.join(tmp, 'pt'); os.makedirs(pdir, exist_ok=True)
        nf = int(round(a.shot_dur * a.fps))
        make_layer(nf, kind, 1.0, 1.0, pdir)
        for i in range(n):
            src, dst = segs[i], os.path.join(tmp, f'q{i:02d}.mp4')
            dx, dy = (i*7) % 40, (i*11) % 30
            fc = f"[0:v][1:v]overlay=x={dx}:y={dy}:format=auto[o]"
            run(['ffmpeg','-y','-i',src,'-framerate',str(a.fps),
                 '-i',os.path.join(pdir,'f%03d.png'),'-filter_complex',fc,
                 '-map','[o]','-t',f'{a.shot_dur}','-c:v','libx264','-crf','20',
                 '-pix_fmt','yuv420p','-r',str(a.fps), dst])
            segs[i] = dst
        print(f"  粒子层 {kind}：{n} 段已叠加")

    # 链式叠化
    filt, cur = [], '0:v'
    off = a.shot_dur - a.fade
    for i in range(1, n):
        lab = f'x{i:02d}'
        filt.append(f"[{cur}][{i}:v]xfade=transition=fade:duration={a.fade}:offset={off:.4f}[{lab}]")
        cur = lab; off += a.shot_dur - a.fade
    fc = ';'.join(filt)
    body = os.path.join(tmp,'body.mp4')
    cmd = ['ffmpeg','-y']
    for s in segs: cmd += ['-i', s]
    cmd += ['-filter_complex', fc, '-map', f'[{cur}]', '-c:v','libx264','-crf','20',
            '-pix_fmt','yuv420p','-r',str(a.fps), body]
    run(cmd)

    total = n*a.shot_dur - (n-1)*a.fade
    print(f"镜数 {n}｜单镜 {a.shot_dur}s｜叠化 {a.fade}s")
    print(f"理论成片 {total:.2f}s（不含片头片尾）")
    run(['ffmpeg','-y','-i',body,'-c','copy', a.out])
    print(f"已输出 {a.out}")

if __name__ == '__main__':
    main()
