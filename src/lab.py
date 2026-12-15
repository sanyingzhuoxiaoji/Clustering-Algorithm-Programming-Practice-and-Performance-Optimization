"""共用实验入口。真实标签只在评价阶段使用，绝不传给聚类算法。"""
import os
for var in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ[var] = '1'  # 小矩阵使用单线程，避免多线程启动成本淹没算法差异

from time import perf_counter
import tracemalloc
import numpy as np
from sklearn.metrics import (adjusted_rand_score, normalized_mutual_info_score,
                             silhouette_samples, davies_bouldin_score, calinski_harabasz_score)
from data import CATALOG, load, generate
from engine import solve

METHODS = {'km': 'K-Means', 'plus': 'K-Means++', 'bisect': '二分 K-Means',
           'route': '改良二分K-Means', 'dbscan': 'DBSCAN', 'single': '层次聚类 · 单链接',
           'ward': '层次聚类 · Ward', 'spectral': '谱聚类'}


def evaluate(X, y, labels):
    # 在相同原始特征空间（高维数据已标准化）计算，不混用嵌入代价和原空间 SSE。
    keep, signal = labels >= 0, y >= 0
    A, z = X[keep], labels[keep]
    groups = np.unique(z)
    m = dict(coverage=keep.mean(), clusters=len(groups), noise=int((~keep).sum()),
             sse=None, sil=None, db=None, ch=None, f1=None,
             ari=adjusted_rand_score(y[signal], labels[signal]),
             nmi=normalized_mutual_info_score(y[signal], labels[signal]))
    if not signal.all():
        m['f1'] = 2 * int((~signal & ~keep).sum()) / int((~signal).sum() + (~keep).sum())
    if len(groups):
        m['sse'] = sum(np.sum((B - B.mean(axis=0)) ** 2) for B in (A[z == g] for g in groups))
    sil = None
    if 1 < len(groups) < len(A):
        values = silhouette_samples(A, z)
        m.update(sil=values.mean(), db=davies_bouldin_score(A, z), ch=calinski_harabasz_score(A, z))
        sil = np.full(len(y), np.nan)
        sil[keep] = values
        sil = [float(v) if np.isfinite(v) else None for v in sil]
    return m, sil


def project(X):
    # 一次 SVD 固定整段回放的 PCA 坐标系，质心和轨迹使用同一变换。
    if X.shape[1] == 2:
        return X, np.c_[X, np.zeros(len(X))], [], lambda a: a
    mean = X.mean(axis=0)
    _, s, V = np.linalg.svd(X - mean, full_matrices=False)
    coords = (X - mean) @ V[:3].T
    return coords[:, :2], coords, (s ** 2 / (s @ s)).tolist(), lambda a: (a - mean) @ V[:2].T


def run(p):
    key, method = p['key'], p['method']
    name, default_k, default_eps = CATALOG[key]
    if method not in METHODS:
        raise ValueError('请选择列表内的算法')

    def number(field, default, low, high, cast=int):
        value = cast(p.get(field, default))
        if not low <= value <= high:
            raise ValueError(f'{field} 应在 {low} 到 {high} 之间')
        return value

    seed = number('seed', 42, 0, 2**32 - 1)
    if key not in ('iris', 'wine') and any(x in p for x in ('n', 'bridges', 'noise')):
        raw, y, names = generate(key, number('n', 360, 60, 1500), seed,
                                 number('noise', 0, 0, .5, float), number('bridges', 0, 0, 100))
    else:
        raw, y, names = load(key)
    X = np.asarray(raw, dtype=float)
    if X.shape[1] > 2:
        X = (X - X.mean(axis=0)) / np.maximum(X.std(axis=0), 1e-12)
    compact = bool(p.get('compact'))
    options = dict(k=number('k', default_k, 2, 15), seed=seed, restarts=number('restarts', 5, 1, 30),
                   neighbors=number('neighbors', 10, 2, 50), alpha=number('alpha', 1, 0, 5, float),
                   cutoff=number('cutoff', 2.6, 1, 20, float), eps=number('eps', default_eps, 1e-8, 100, float),
                   minpts=number('minpts', 5, 2, 100), modules=p.get('modules', '1234'), trace=not compact)
    # 请求串行执行；记录求解期间可追踪的峰值分配，不等同于整个进程的 RSS。
    tracemalloc.start()
    try:
        start = perf_counter()
        out = solve(X, method, **options)
        ms = (perf_counter() - start) * 1000
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    labels = np.asarray(out['labels'], dtype=int)
    metrics, sil = evaluate(X, y, labels)
    metrics.update(ms=ms, mb=peak / 2**20, iterations=out['iterations'])
    xy, xyz, variance, project2 = project(X)
    result = dict(xy=xy, labels=labels, metrics=metrics)
    if compact:
        return result
    frames = out['steps'] or [dict(labels=labels, centers=[], paths=[], split=None, cost=metrics['sse'])]
    for step in frames:
        if len(step['centers']):
            step['centers'] = project2(np.asarray(step['centers']))
        step['paths'] = [project2(np.asarray(t)) for t in step['paths'] if len(t)]
    return dict(result, X=raw, y=y, names=names, xyz=xyz, variance=variance, steps=frames,
                key=key, name=name, method=method, params=options, density=out['density'],
                edges=out['edges'], embedding=out['embedding'], silhouette=sil)
