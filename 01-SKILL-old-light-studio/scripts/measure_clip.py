#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_clip.py —— 剪辑反推的机器测量层

把「目测」换成「实测」。输出 JSON，供逆向拆解直接当 C1 事实锚点使用。
依赖：ffmpeg / ffprobe / python3 / numpy / Pillow

用法：
  python3 measure_clip.py 片子.mp4 --json out.json
  python3 measure_clip.py 片子.mp4                    # 直接打印
  python3 measure_clip.py 片子.mp4 --fps-sample 4     # 抽帧更密（更准更慢）
  python3 measure_clip.py 片子.mp4 --scene 0.25      # 场景法阈值
  python3 measure_clip.py 片子.mp4 --width 480       # 分析分辨率

本脚本只测「能测的」。测不出的项（焦段、光比、蒙版形状、真实色温K、颗粒绝对值、
三层音轨分离）不在输出里，强行要就是编造。
"""

import argparse
import json
import subprocess
import sys

import numpy as np
from PIL import Image


# ---------------------------------------------------------------- 基础

def run(cmd, binary=False):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0 and not p.stdout:
        sys.stderr.write(p.stderr.decode("utf-8", "ignore")[:800])
        raise RuntimeError("ffmpeg/ffprobe 调用失败")
    return p.stdout if binary else p.stdout.decode("utf-8", "ignore")


def probe(path):
    out = run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", path
    ])
    meta = json.loads(out)
    v = None
    a = None
    for s in meta.get("streams", []):
        if s.get("codec_type") == "video" and v is None:
            v = s
        elif s.get("codec_type") == "audio" and a is None:
            a = s
    info = {
        "duration": float(meta.get("format", {}).get("duration", 0.0)),
        "has_video": v is not None,
        "has_audio": a is not None,
    }
    if v:
        info["width"] = int(v.get("width", 0))
        info["height"] = int(v.get("height", 0))
        info["fps"] = v.get("r_frame_rate", "0/1")
    return info


def read_frames(path, fps_sample=2, width=320):
    """抽帧成 (N,H,W,3) uint8，按 fps_sample 每秒取几帧。"""
    cmd = [
        "ffmpeg", "-v", "error", "-i", path,
        "-vf", f"fps={fps_sample},scale={width}:-2",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = run(cmd, binary=True)
    if not raw:
        return np.zeros((0, 1, 1, 3), np.uint8), 0, 0
    frame_bytes = width * 3  # 占位，下面用实际高度修正
    # 先探测高度
    probe_out = run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "json", path,
    ])
    st = json.loads(probe_out)["streams"][0]
    h = int(round(int(st["height"]) * width / int(st["width"]) / 2) * 2)
    frame_bytes = width * h * 3
    n = len(raw) // frame_bytes
    if n == 0:
        return np.zeros((0, 1, 1, 3), np.uint8), width, h
    arr = np.frombuffer(raw[: n * frame_bytes], np.uint8)
    arr = arr.reshape(n, h, width, 3)
    return arr, width, h


def read_audio_mono(path, sr=16000):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vn",
           "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    raw = run(cmd, binary=True)
    if not raw:
        return np.zeros(0), sr
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0, sr


# ---------------------------------------------------------------- 色彩与画质

def gray_of(frames):
    return (0.299 * frames[..., 0] + 0.587 * frames[..., 1]
            + 0.114 * frames[..., 2]).astype(np.float32)


def laplacian(g):
    k = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], np.float32)
    out = np.zeros_like(g)
    out[1:-1, 1:-1] = (
        g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
        - 4 * g[1:-1, 1:-1]
    )
    return out


def box3(g):
    out = np.zeros_like(g)
    out[1:-1, 1:-1] = (
        g[:-2, :-2] + g[:-2, 1:-1] + g[:-2, 2:]
        + g[1:-1, :-2] + g[1:-1, 1:-1] + g[1:-1, 2:]
        + g[2:, :-2] + g[2:, 1:-1] + g[2:, 2:]
    ) / 9.0
    return out


def lag1_corr(res):
    """高通残差的水平 1 像素自相关。接近 -0.5 = 细白噪；趋 0 或正 = 颗粒成团/被降噪。"""
    a = res[:, :-1].ravel()
    b = res[:, 1:].ravel()
    if a.size < 16:
        return None
    sa, sb = a.std(), b.std()
    if sa < 1e-6 or sb < 1e-6:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def color_stats(frames):
    f = frames.astype(np.float32)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    return {
        "warm_cool": round(float((r.mean() - b.mean()) / 255.0), 4),
        "green_magenta": round(float((g.mean() - (r.mean() + b.mean()) / 2) / 255.0), 4),
    }


def quality_stats(frames):
    g = gray_of(frames)
    gp = g.ravel()
    out = {
        "luma_mean": round(float(gp.mean()), 2),
        "contrast_p95_p5": round(float(np.percentile(gp, 95) - np.percentile(gp, 5)), 2),
        "black_level_p1": round(float(np.percentile(gp, 1)), 2),
        "white_point_p99": round(float(np.percentile(gp, 99)), 2),
    }

    # 饱和度（HSV 的 S，只统计 V>0.08 的像素，避免把纯黑算成高饱和）
    mx = f32 = frames.astype(np.float32) / 255.0
    v = mx.max(axis=2)
    s = np.where(v > 1e-3, (mx.max(axis=2) - mx.min(axis=2)) / np.maximum(v, 1e-3), 0.0)
    m = v > 0.08
    out["saturation_mean"] = round(float(s[m].mean()) if m.any() else 0.0, 4)

    # 噪声 σ（拉普拉斯响应的 MAD 估计）
    lap = laplacian(g)
    mad = float(np.median(np.abs(lap)))
    out["noise_sigma"] = round(mad / 0.6745 if mad > 0 else 0.0, 3)

    # 锐度
    out["sharpness"] = round(float(np.mean(np.abs(lap))), 3)

    # 颗粒相关性（高通残差）
    res = g - box3(g)
    out["grain_corr_lag1"] = (
        round(lag1_corr(res), 4) if lag1_corr(res) is not None else None
    )

    # 顶白丢失比例（雪地是否顶到 255）
    out["clipped_white_ratio"] = round(float(np.mean(gp >= 254.5)), 4)
    return out


# ---------------------------------------------------------------- 切点

def detect_cuts(frames, fps, scene_th=0.25):
    if frames.shape[0] < 2:
        return [], [], []
    g = gray_of(frames)
    # 差分法：相邻帧像素差均值
    diff = np.abs(np.diff(g, axis=0)).reshape(g.shape[0] - 1, -1).mean(axis=1)
    diff_n = diff / 255.0
    # 场景法：灰度直方图 L1
    scene = []
    for i in range(g.shape[0] - 1):
        h1, _ = np.histogram(g[i], bins=32, range=(0, 255))
        h2, _ = np.histogram(g[i + 1], bins=32, range=(0, 255))
        h1 = h1 / max(h1.sum(), 1)
        h2 = h2 / max(h2.sum(), 1)
        scene.append(0.5 * np.abs(h1 - h2).sum())
    scene = np.array(scene)

    # 差分法：自适应阈值 + 最小间隔
    thr = diff_n.mean() + 2.5 * diff_n.std() if diff_n.std() > 0 else 1.0
    min_gap = max(1, int(0.3 * fps))
    cuts_diff = []
    last = -10 ** 9
    for i in np.argsort(-diff_n):
        if diff_n[i] < thr:
            break
        if i - last < min_gap:
            continue
        cuts_diff.append(i)
        last = i
    cuts_diff = sorted(cuts_diff)

    cuts_scene = [i for i, v in enumerate(scene) if v >= scene_th]

    # 合并：差分法主导，场景法补充
    merged = sorted(set(cuts_diff) | set(
        c for c in cuts_scene
        if all(abs(c - d) > min_gap for d in cuts_diff)
    ))

    def to_sec(idx):
        return round((idx + 1) / fps, 3)  # 第 i 与 i+1 帧之间

    # 同一个接点在叠化区会被连续命中两次，按 0.8s 窗口聚类去重（相邻真接点间隔 >2s，安全）
    def collapse(seq):
        out = []
        for c in sorted(seq):
            if out and c - out[-1] < 0.8:
                continue
            out.append(c)
        return out

    merged_s = collapse([to_sec(i) for i in merged])
    diff_s = collapse([to_sec(i) for i in cuts_diff])
    scene_s = collapse([to_sec(i) for i in cuts_scene])
    return merged_s, diff_s, scene_s


# ---------------------------------------------------------------- 音频

def audio_stats(sig, sr):
    if sig.size == 0:
        return {"dbfs": None, "noise_floor_dbfs": None,
                "band_ratio": None, "bpm_estimate": None}
    rms = float(np.sqrt(np.mean(sig ** 2)) + 1e-12)
    dbfs = round(20 * np.log10(max(rms, 1e-6)), 2)

    # 底噪：按 20ms 一窗算 RMS，取第 5 分位
    win = max(1, int(0.02 * sr))
    n = sig.size // win
    if n > 0:
        fr = sig[: n * win].reshape(n, win)
        w_rms = np.sqrt((fr ** 2).mean(axis=1) + 1e-12)
        floor = float(np.percentile(w_rms, 5))
        nf = round(20 * np.log10(max(floor, 1e-6)), 2)
    else:
        nf = None

    # 分带能量
    spec = np.abs(np.fft.rfft(sig))
    freqs = np.fft.rfftfreq(sig.size, 1.0 / sr)
    total = float(spec.sum() + 1e-12)
    lo = float(spec[freqs < 300].sum()) / total
    mid = float(spec[(freqs >= 300) & (freqs < 2000)].sum()) / total
    hi = float(spec[freqs >= 2000].sum()) / total
    band = {"low": round(lo, 3), "mid": round(mid, 3), "high": round(hi, 3)}

    # BPM：能量包络自相关，40–200 BPM
    env = np.abs(sig)
    hop = max(1, int(sr / 100))
    m = env.size // hop
    env = env[: m * hop].reshape(m, hop).mean(axis=1) if m > 4 else env
    env = env - env.mean()
    if env.std() < 1e-6 or env.size < 16:
        bpm = None
    else:
        ac = np.correlate(env, env, "full")[env.size - 1:]
        ac = ac / ac[0]
        lo_lag = int(100 / 200 * 100)  # 200 BPM 对应 0.3s
        hi_lag = int(100 / 40 * 100)   # 40 BPM 对应 1.5s
        lo_lag = max(lo_lag, 1)
        hi_lag = min(hi_lag, ac.size - 1)
        if hi_lag <= lo_lag:
            bpm = None
        else:
            seg = ac[lo_lag:hi_lag]
            k = int(np.argmax(seg))
            lag_frames = lo_lag + k
            period = lag_frames / 100.0
            bpm = round(60.0 / period, 1) if period > 0 else None

    return {"dbfs": dbfs, "noise_floor_dbfs": nf,
            "band_ratio": band, "bpm_estimate": bpm}


# ---------------------------------------------------------------- 主流程

def measure(path, fps_sample=2, width=320, scene_th=0.25):
    info = probe(path)
    result = {"file": path, "probe": info}

    if info["has_video"]:
        frames, w, h = read_frames(path, fps_sample=fps_sample, width=width)
        fps = float(fps_sample)
        if frames.shape[0] >= 2:
            cuts, cd, cs = detect_cuts(frames, fps, scene_th)
            result["cuts_seconds"] = cuts
            result["two_detectors"] = {"diff": cd, "scene": cs}
            result.update(color_stats(frames))
            result.update(quality_stats(frames))
        result["analyzed_frames"] = int(frames.shape[0])
        result["analyze_width"] = w

    if info["has_audio"]:
        sig, sr = read_audio_mono(path)
        result.update(audio_stats(sig, sr))

    return result


def main():
    ap = argparse.ArgumentParser(description="剪辑反推机器测量层")
    ap.add_argument("path")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--fps-sample", type=float, default=2.0)
    ap.add_argument("--width", type=int, default=320)
    ap.add_argument("--scene", type=float, default=0.25)
    args = ap.parse_args()

    res = measure(args.path, args.fps_sample, args.width, args.scene)
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            f.write(txt)
        print("written:", args.json_out)
    else:
        print(txt)


if __name__ == "__main__":
    main()
