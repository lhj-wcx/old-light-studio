#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cinematic_grade.py

⚠️ 实测结论：AI 出的图已经平衡好，机器调色只会弄坏它。
   四版实测（青橙 / 泛黄 / 分离色调 / 极轻）全部不如原图，
   症状固定为"发黄、发暗、像隔了一层玻璃"。
   正确做法：原图直出 → 只加飘雪/运镜/胶片抖动 → 颗粒在剪映加。
   本脚本只用于"某一镜明显偏色"时单镜救场，禁止整片统一跑。

 —— 电影级调色 + 高光泛光（halation）+ 暗角 + 颗粒

和"滤镜"的区别：滤镜是整体套一层，电影感是四件不同的事一起做——
  1. 分离色相：暗部往青绿压、高光往暖黄提（teal & orange）
  2. 高光泛光：高光区抽出→模糊→染橙红→叠回去，这是胶片感最核心的一步
  3. 暗角：四周压暗，视线收进中心
  4. 颗粒：不是噪点，是"胶片乳剂"的细颗粒

顺序不能乱：调色 → 泛光 → 暗角 → 颗粒（颗粒必须最后，否则会被后面压掉）。

用法：
  python3 cinematic_grade.py <图或视频> out.mp4 [--dur 3.1] \
      [--teal 1.0] [--halation 0.35] [--vignette 0.35] [--grain 18]
"""
import argparse, os, subprocess, sys

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--dur', type=float, default=3.1)
    ap.add_argument('--teal', type=float, default=1.0, help='青橙分离强度')
    ap.add_argument('--halation', type=float, default=0.22, help='高光泛光强度')
    ap.add_argument('--vignette', type=float, default=0.12)
    ap.add_argument('--grain', type=int, default=18)
    ap.add_argument('--contrast', type=float, default=1.0)
    ap.add_argument('--warm', type=int, default=4720, help='色温K，越低越黄')
    ap.add_argument('--warm-mix', type=float, default=0.0)
    ap.add_argument('--soft', type=float, default=0.0, help='镜头柔化 sigma，0 关闭')
    ap.add_argument('--in-video', action='store_true', help='输入是视频，按原时长处理')
    a = ap.parse_args()

    t = a.teal
    # 暗部压青（蓝绿抬、红降）；高光提暖（红黄抬）
    # 怀旧向：不是青橙（那是现代片），是"发黄发闷"——
    # 暗部带褐不是青，高光带黄不是白，黑位抬起（真正的黑变深褐）
    ct = f"colortemperature=temperature={a.warm}:mix={a.warm_mix:.2f}"
    # 分离色调：只让"高光"变暖，"阴影"保持冷——这是真实的光
    # （整体泛黄=隔玻璃；高光暖+阴影冷=真实且有旧味）
    cb = (f"colorbalance="
          f"rh={0.055*t:.3f}:gh={0.020*t:.3f}:bh={-0.055*t:.3f}:"
          f"bs={0.030*t:.3f}:rs={-0.012*t:.3f}:bm={0.020*t:.3f}")
    # S 曲线：压暗部、提中高光
    # 褪色胶片曲线：0→0.085（黑位抬起，纯黑变深褐）；1→0.945（高光收顶，雪不刺眼）
    # 只压一点点高光，黑位几乎不动——把黑抬起来就是"隔玻璃"的元凶
    curves = "curves=master='0/0.012 0.5/0.495 1/0.985'"
    eq = f"eq=contrast={1.03*a.contrast:.2f}:saturation=0.88:gamma=1.0"
    hal = (f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
           f"crop=1080:1920,setsar=1,split=2[base][hi];"
           f"[hi]colorlevels=rimin=0.62:gimin=0.62:bimin=0.62,"
           f"gblur=sigma=22,colorchannelmixer=rr=1.0:gg=0.32:bb=0.12[hal];"
           f"[base][hal]blend=all_mode=screen:all_opacity={a.halation:.2f}[glow]")
    vin = f"vignette=angle=PI/{5.0-a.vignette*2:.2f}" if a.vignette > 0 else "null"
    # 颗粒只在单图/短片加；视频输入必须跳过——noise 滤镜在长视频上会让
    # x264 码率爆到 300MB+ 且时长失控（实测 s1→s3 涨到 314MB），
    # 长片颗粒请在剪映"调节-颗粒"里加（见引擎05）
    grain_part = f"noise=alls={a.grain}:allf=t," if not a.in_video else ""
    soft_part = f"gblur=sigma={a.soft:.2f}," if a.soft > 0 else ""
    # 高光保护：雪地这种亮部大面积场景，泛光会把细节糊掉，必须收顶
    protect = "colorlevels=rimax=0.93:gimax=0.93:bimax=0.93"
    fc = (hal + f";[glow]{cb},{curves},{eq},{protect},{vin},"
          f"noise=alls={a.grain}:allf=t+u,format=yuv420p[out]")
    if a.in_video:
        try:
            dur = subprocess.run(['ffprobe','-v','error','-show_entries',
                'format=duration','-of','csv=p=0',a.src],
                capture_output=True,text=True).stdout.strip()
        except Exception:
            dur = str(a.dur)
        cmd = ['ffmpeg','-y','-i',a.src,'-filter_complex',fc,
               '-map','[out]','-t',dur,'-c:v','libx264','-crf','20',
               '-pix_fmt','yuv420p','-r','30',a.out]
    else:
        cmd = ['ffmpeg','-y','-loop','1','-i',a.src,'-filter_complex',fc,
               '-map','[out]','-t',f'{a.dur}','-c:v','libx264','-crf','19',
               '-pix_fmt','yuv420p','-r','30',a.out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-1800:], file=sys.stderr); sys.exit(1)
    print(f"已输出 {a.out}｜青橙{a.teal}｜泛光{a.halation}｜暗角{a.vignette}｜颗粒{a.grain}")

if __name__ == '__main__':
    main()
