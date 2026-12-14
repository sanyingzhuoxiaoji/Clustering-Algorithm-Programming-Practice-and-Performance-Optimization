"""内置测试样例：样例目录（CATALOG）、CSV 读取（load）与参数化重新生成（generate）。

约定
----
* 所有特征均为原始单位，本模块不做任何标准化；标准化由调用方在聚类前完成。
* 真实标签 y：0,1,2,… 表示结构簇，-1 表示额外注入的噪声点 / 桥接点。
* CSV 为 UTF-8（带 BOM，便于 Excel 直接打开），首行是“特征名…,真实标签”。

直接运行 ``python data.py`` 会把全部内置样例导出到 sample/*.csv；
只有这个导出模式需要 scikit-learn（读取 UCI 的 Iris / Wine），运行时只需要 numpy。
"""
import csv
import sys
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------- 样例目录与默认参数

# id -> (中文名, 建议 K, 建议 eps)
# eps 的含义：对“默认参数生成的样例”做 z 分数标准化后，按 k 距离图拐点估计的 DBSCAN 半径（minpts=5）。
# 重新生成（改 n / noise / bridges）后密度会变，可改用 suggest_eps(X) 现算。
CATALOG = {
    "blobs":   ("高斯团簇（5簇）", 5, 0.0),
    "density": ("密度差异（4簇）", 4, 0.0),
    "unequal": ("规模不等（4簇）", 4, 0.0),
    "noisy":   ("含噪团簇（4簇）", 4, 0.0),
    "bridge":  ("桥接连通（3簇）", 3, 0.0),
    "moons":   ("双月牙（2簇）", 2, 0.0),
    "circles": ("同心圆（2簇）", 2, 0.0),
    "rings":   ("同心圆环（3簇）", 3, 0.0),
    "iris":    ("鸢尾花（3类）", 3, 0.0),
    "wine":    ("葡萄酒（3类）", 3, 0.0),
}

# 导出内置样例时使用的生成参数；generate(key) 省略参数时也取这里的值。
#   n        结构样本数（不含噪声与桥接点）
#   noise    噪声比例，噪声点数 = round(n * noise)
#   bridges  桥接点个数，仅 bridge 样例使用
# 总点数 = n + round(n * noise) + bridges
DEFAULTS = {
    "blobs":   dict(n=300, seed=42, noise=0.00, bridges=0),
    "density": dict(n=320, seed=42, noise=0.00, bridges=0),
    "unequal": dict(n=340, seed=42, noise=0.00, bridges=0),
    "noisy":   dict(n=300, seed=42, noise=0.15, bridges=0),
    "bridge":  dict(n=300, seed=42, noise=0.00, bridges=24),
    "moons":   dict(n=320, seed=42, noise=0.00, bridges=0),
    "circles": dict(n=340, seed=42, noise=0.00, bridges=0),
    "rings":   dict(n=360, seed=42, noise=0.00, bridges=0),
    "iris":    dict(n=150, seed=42, noise=0.00, bridges=0),   # 完整 150 条
    "wine":    dict(n=178, seed=42, noise=0.00, bridges=0),   # 完整 178 条
}

# id -> 特征名（画图时的坐标轴名 / 并行坐标名）
FEATURES = {
    "blobs":   ["横坐标x", "纵坐标y"],
    "density": ["横坐标x", "纵坐标y"],
    "unequal": ["横坐标x", "纵坐标y"],
    "noisy":   ["横坐标x", "纵坐标y"],
    "bridge":  ["横坐标x", "纵坐标y"],
    "moons":   ["横坐标x", "纵坐标y"],
    "circles": ["横坐标x", "纵坐标y"],
    "rings":   ["横坐标x", "纵坐标y"],
    "iris":    ["花萼长度(cm)", "花萼宽度(cm)", "花瓣长度(cm)", "花瓣宽度(cm)"],
    "wine":    ["酒精", "苹果酸", "灰分", "灰分碱度", "镁", "总酚", "黄酮类", "非黄酮酚",
                "原花青素", "颜色强度", "色调", "OD280/OD315", "脯氨酸"],
}

_CSV_LABEL = "真实标签"


def _sample_dir():
    """定位 sample 目录：打包后用随程序携带的目录，源码运行时用项目根目录下的 sample。"""
    roots = []
    if getattr(sys, "frozen", False):                      # PyInstaller 打包后
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(Path(meipass))                    # 单文件模式：解包临时目录
        roots.append(Path(sys.executable).resolve().parent)  # 目录模式：exe 旁边
    roots.append(Path(__file__).resolve().parent.parent)   # 源码运行：src 的上一级
    for root in roots:
        if (root / "sample").is_dir():
            return root / "sample"
    return roots[-1] / "sample"                            # 首次导出前目录还不存在


SAMPLE_DIR = _sample_dir()


def _csv_path(key):
    return SAMPLE_DIR / f"{key}.csv"


# ---------------------------------------------------------------- 合成样例的几何结构

_PENTAGON = np.radians([90, 162, 234, 306, 18])      # 五个团簇摆在正五边形顶点


def _counts(n, shares):
    """按比例把 n 个样本分给各类（最大余数法，总数恰好为 n）。"""
    raw = np.asarray(shares, dtype=float) / sum(shares) * n
    out = np.floor(raw).astype(int)
    rest = np.argsort(-(raw - out), kind="stable")
    out[rest[: n - out.sum()]] += 1
    return out


def _blobs(rng, n, centers, stds, shares):
    """各向同性高斯团簇：centers 中心，stds 标准差，shares 样本比例。"""
    X, y = [], []
    for k, m in enumerate(_counts(n, shares)):
        X.append(rng.normal(centers[k], stds[k], size=(m, 2)))
        y.append(np.full(m, k))
    return np.vstack(X), np.concatenate(y)


def _gen_blobs(rng, n, bridges):
    """5 个大小、疏密都相近的团簇：K-Means 的基准样例。"""
    centers = np.column_stack([5 * np.cos(_PENTAGON), 5 * np.sin(_PENTAGON)])
    return _blobs(rng, n, centers, [0.85] * 5, [1] * 5)


def _gen_density(rng, n, bridges):
    """4 个中心相距很远、但疏密差别很大的团簇（点数相同，标准差 0.4 ~ 1.6）。"""
    centers = [(-5.5, -4.5), (5.5, -4.5), (-5.5, 4.5), (5.5, 4.5)]
    return _blobs(rng, n, centers, [1.6, 0.8, 1.1, 0.4], [1] * 4)


def _gen_unequal(rng, n, bridges):
    """4 个标准差相同、规模悬殊的团簇（45% / 25% / 18% / 12%）。"""
    centers = [(0.0, 0.0), (-8.5, 2.5), (7.0, 6.5), (2.0, -9.0)]
    return _blobs(rng, n, centers, [0.9] * 4, [0.45, 0.25, 0.18, 0.12])


def _gen_noisy(rng, n, bridges):
    """4 个团簇，默认再撒 15% 的均匀噪声点（见 DEFAULTS）。"""
    centers = [(-5.0, -4.5), (5.0, -4.5), (-5.0, 4.5), (5.0, 4.5)]
    return _blobs(rng, n, centers, [1.0] * 4, [1] * 4)


_BRIDGE_CENTERS = [(-6.5, -4.5), (6.5, -4.5), (0.0, 6.0)]
_BRIDGE_LINKS = [(0, 1), (1, 2)]                       # 桥接点铺在 0-1、1-2 两段连线上


def _gen_bridge(rng, n, bridges):
    """3 个团簇，团簇之间用一条稀疏的点链连起来（桥接点标签 -1）。

    桥接点间距明显大于团簇内部点距：单链接会沿点链“串”成一簇，DBSCAN 则把它们视作噪声。
    """
    X, y = _blobs(rng, n, _BRIDGE_CENTERS, [0.9] * 3, [1] * 3)
    if bridges <= 0:
        return X, y
    reach = 2.2 * 0.9                                   # 连线从团簇边缘（约 2.2σ）开始
    segments = []
    for a, b in _BRIDGE_LINKS:
        ca, cb = np.array(_BRIDGE_CENTERS[a]), np.array(_BRIDGE_CENTERS[b])
        u = (cb - ca) / np.linalg.norm(cb - ca)
        segments.append((ca + reach * u, cb - reach * u))
    lengths = [np.linalg.norm(end - start) for start, end in segments]
    chain = []
    for (start, end), m in zip(segments, _counts(bridges, lengths)):
        u = (end - start) / np.linalg.norm(end - start)
        normal = np.array([-u[1], u[0]])
        along = (np.arange(m) + rng.uniform(0.15, 0.85, m)) / m     # 近似等距、带抖动
        chain.append(start + np.outer(along, end - start)
                     + rng.normal(0, 0.12, (m, 1)) * normal)        # 垂直方向少量抖动
    X = np.vstack([X, *chain])
    y = np.concatenate([y, np.full(bridges, -1)])
    return X, y


def _gen_moons(rng, n, bridges):
    """两个相互咬合的半圆月牙（噪声 σ=0.45）。"""
    m0, m1 = _counts(n, [1, 1])
    t0 = rng.uniform(0, np.pi, m0)
    t1 = rng.uniform(0, np.pi, m1)
    upper = np.column_stack([4.5 * np.cos(t0), 4.5 * np.sin(t0)])
    lower = np.column_stack([4.5 * (1 - np.cos(t1)), 4.5 * (0.5 - np.sin(t1))])
    X = np.vstack([upper, lower]) + rng.normal(0, 0.45, (n, 2)) + (-2.25, -1.125)
    return X, np.concatenate([np.zeros(m0, dtype=int), np.ones(m1, dtype=int)])


def _gen_circles(rng, n, bridges):
    """内部实心圆盘 + 外部细圆环，两者同心。"""
    m0, m1 = _counts(n, [1, 1])
    r = 2.3 * np.sqrt(rng.uniform(0, 1, m0))                       # 圆盘内面积均匀
    theta = rng.uniform(0, 2 * np.pi, m0)
    disk = np.column_stack([r * np.cos(theta), r * np.sin(theta)])
    theta = rng.uniform(0, 2 * np.pi, m1)
    radius = 6.2 + rng.normal(0, 0.22, m1)                         # 圆环带径向噪声
    ring = np.column_stack([radius * np.cos(theta), radius * np.sin(theta)])
    X = np.vstack([disk, ring])
    return X, np.concatenate([np.zeros(m0, dtype=int), np.ones(m1, dtype=int)])


_RING_RADII = (2.4, 4.6, 6.8)


def _gen_rings(rng, n, bridges):
    """三层同心圆环，各环点数与周长（半径）成正比。"""
    parts = _counts(n, _RING_RADII)
    theta = rng.uniform(0, 2 * np.pi, n)
    base = np.concatenate([np.full(m, r) for m, r in zip(parts, _RING_RADII)])
    radius = base + rng.normal(0, 0.16, n)
    X = np.column_stack([radius * np.cos(theta), radius * np.sin(theta)])
    y = np.concatenate([np.full(m, k) for k, m in enumerate(parts)])
    return X, y


# id -> 结构生成函数 (rng, n, bridges) -> (X, y)；iris / wine 直接读 CSV
_SYNTH = {
    "blobs": _gen_blobs,
    "density": _gen_density,
    "unequal": _gen_unequal,
    "noisy": _gen_noisy,
    "bridge": _gen_bridge,
    "moons": _gen_moons,
    "circles": _gen_circles,
    "rings": _gen_rings,
}


def _add_noise(rng, X, y, m):
    """在结构点的包围盒（外扩 8%）内均匀撒 m 个噪声点，标签 -1。"""
    if m <= 0:
        return X, y
    lo, hi = X.min(axis=0), X.max(axis=0)
    pad = 0.08 * (hi - lo)
    noise = rng.uniform(lo - pad, hi + pad, size=(m, X.shape[1]))
    return np.vstack([X, noise]), np.concatenate([y, np.full(m, -1)])


def _resample(rng, X, y, n):
    """真实数据集只有固定条数，按类别比例重采样到 n 条：不足则抽取子集，超出则有放回补齐。"""
    if n == len(y):
        return X, y
    classes = np.unique(y)
    sizes = np.array([(y == c).sum() for c in classes])
    if n < len(y):
        take = [np.sort(rng.choice(np.flatnonzero(y == c), m, replace=False))
                for c, m in zip(classes, _counts(n, sizes))]
        idx = np.sort(np.concatenate(take))
        return X[idx], y[idx]
    extra = [rng.choice(np.flatnonzero(y == c), m, replace=True)
             for c, m in zip(classes, _counts(n - len(y), sizes))]
    idx = np.concatenate(extra)
    return np.vstack([X, X[idx]]), np.concatenate([y, y[idx]])


# ---------------------------------------------------------------- 对外接口

def load(key):
    """读取已导出的内置样例 sample/<key>.csv -> (X, y, names)。"""
    with open(_csv_path(key), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    names = rows[0][:-1]
    table = np.array(rows[1:], dtype=float)
    return np.ascontiguousarray(table[:, :-1]), table[:, -1].astype(int), names


def generate(key, n=None, seed=None, noise=None, bridges=None):
    """按参数重新生成样例 -> (X, y, names)；省略的参数取 DEFAULTS[key]。

    n        结构样本数（100 ~ 1000）
    seed     随机种子；合成样例换种子即换一批点，iris / wine 的样本池不变
    noise    噪声比例（0 ~ 0.4）：额外撒 round(n * noise) 个噪声点，标签 -1
    bridges  桥接点个数（0 ~ 60），仅 bridge 样例有效，标签 -1
    合成样例坐标保留 4 位小数，因此 generate(key) 与 load(key) 完全一致。
    """
    d = DEFAULTS[key]
    n = int(d["n"] if n is None else n)
    seed = int(d["seed"] if seed is None else seed)
    noise = float(d["noise"] if noise is None else noise)
    bridges = int(d["bridges"] if bridges is None else bridges)
    rng = np.random.default_rng(seed)
    m_noise = int(round(n * noise))
    if key in _SYNTH:
        X, y = _SYNTH[key](rng, n, bridges)
        X, y = _add_noise(rng, np.round(X, 4), y, m_noise)
        order = rng.permutation(len(y))
        X, y = X[order], y[order]
    else:
        X, y, _ = load(key)
        X, y = _add_noise(rng, *_resample(rng, X, y, n), m_noise)
    return X, y.astype(int), list(FEATURES[key])


def suggest_eps(X, minpts=5):
    """估计 DBSCAN 的 eps：对 X 做 z 分数标准化（与聚类前的标准化一致），
    取每个点到第 (minpts-1) 个近邻的距离，升序排列后取 k 距离曲线的拐点。"""
    Z = (X - X.mean(axis=0)) / X.std(axis=0)
    dist = np.sqrt(((Z[:, None, :] - Z[None, :, :]) ** 2).sum(axis=-1))
    kdist = np.sort(dist, axis=1)[:, minpts - 1]
    kdist.sort()
    curve = (kdist - kdist[0]) / (kdist[-1] - kdist[0])       # 归一化到 [0, 1]
    return float(kdist[np.argmax(curve - np.linspace(0, 1, len(curve)))])


# ---------------------------------------------------------------- 导出脚本

def _export():
    """导出全部内置样例到 sample/<id>.csv，并打印建议 eps 供校对 CATALOG。"""
    from sklearn import datasets          # 只有导出模式需要 scikit-learn

    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    for key, (name, k, eps) in CATALOG.items():
        if key in _SYNTH:
            X, y, _ = generate(key)
        elif key == "iris":
            raw = datasets.load_iris()
            X, y = raw.data.astype(float), raw.target.astype(int)
        else:
            raw = datasets.load_wine()
            X, y = raw.data.astype(float), raw.target.astype(int)
        with open(_csv_path(key), "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow([*FEATURES[key], _CSV_LABEL])
            for row, label in zip(X, y):
                writer.writerow([*(repr(float(v)) for v in row), int(label)])
        guess = suggest_eps(X)
        print(f"{key:8s} {name}  n={len(y)} d={X.shape[1]}  建议K={k}  eps={guess:.3f}"
              f"{'' if abs(guess - eps) < 0.0006 else f'  (CATALOG 中为 {eps})'}")


if __name__ == "__main__":
    _export()
