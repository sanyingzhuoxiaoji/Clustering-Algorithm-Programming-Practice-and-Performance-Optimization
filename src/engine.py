"""从 Lloyd 迭代到二分 K-Means，再到密度感知的谱空间二分。

训练只接收特征矩阵。每次试分都在同一训练空间比较加权 SSE；为便于回放，
把中间分配对应的中心同时记录在输入空间，而不是把谱坐标误画在原图上。
"""
from dataclasses import dataclass

import numpy as np
from scipy.cluster.hierarchy import linkage, cut_tree
from scipy.linalg import eigh
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from sklearn.cluster import DBSCAN


@dataclass
class Partition:
    labels: np.ndarray
    cost: float
    paths: list


def local_scale(X, neighbors):
    # 距离适度混合全局与局部参考尺度，防止把整个稀疏簇当作孤立点。
    distances, ids = cKDTree(X).query(X, k=min(len(X), neighbors + 1))
    radius = np.maximum(distances[:, -1], 1e-10)
    median = np.median(radius)
    # 邻域中的桥接点可能彼此相邻，纯局部比值会掩盖整条稀疏链。
    local = np.median(radius[ids[:, 1:]], axis=1)
    reference = median ** .75 * local ** .25
    return radius, reference / radius


def spectral_space(X, k, neighbors, weights, trace):
    """M4：自调尺度高斯核，低权重桥接点的边同步减弱，取归一化邻接矩阵最大特征向量。"""
    n = len(X)
    d, j = cKDTree(X).query(X, k=min(neighbors+1, n))
    i = np.arange(n)[:, None]
    radius = np.maximum(d[:, -1], 1e-10)
    scale = np.minimum(radius, np.median(radius) * 1.5)
    edges = np.exp(-d**2 / (scale[:, None] * scale[j])) * weights[:, None] * weights[j]
    W = np.zeros((n, n))
    W[i, j] = edges
    W = np.maximum(W, W.T)
    np.fill_diagonal(W, 0)
    links = []
    if trace:
        a, b = np.nonzero(np.triu(W))
        links = list(zip(a, b, W[a, b]))
    # 微弱的全局背景连接，避免孤立分量度为零；度归一化后等价于 L_sym 的最小特征空间。
    W += 1e-10 / n
    inv = 1 / np.sqrt(W.sum(axis=1))
    W *= inv[:, None]
    W *= inv[None, :]
    _, basis = eigh(W, subset_by_index=(n-k, n-1), check_finite=False, overwrite_a=True)
    return basis / np.maximum(np.linalg.norm(basis, axis=1, keepdims=True), 1e-12), links


def mean(X, weights):
    return np.average(X, axis=0, weights=weights)


def cost(X, weights):
    delta = X - mean(X, weights)
    return float(weights @ np.einsum('ij,ij->i', delta, delta))


def initialize(X, k, rng, prior):
    if prior is None:
        return rng.choice(len(X), k, replace=False)
    # M1：首点按密度先验，后续点按密度先验 × 到最近中心的距离平方采样。
    selected = []
    odds = prior.copy()
    nearest = np.full(len(X), np.inf)
    for _ in range(k):
        if not odds.sum():
            odds = np.ones(len(X))
            odds[selected] = 0
        idx = rng.choice(len(X), p=odds / odds.sum())
        selected.append(idx)
        delta = X - X[idx]
        nearest = np.minimum(nearest, np.einsum('ij,ij->i', delta, delta))
        odds = prior * nearest
    return selected


def solve(X, method, k, seed=42, restarts=5, neighbors=10, alpha=1., cutoff=2.6,
          eps=.25, minpts=5, modules='1234', trace=True):
    rng = np.random.default_rng(seed)
    n = len(X)
    active = modules if method == 'route' else ('34' if method == 'spectral' else '')
    steps, edges = [], []
    embedding = density = None
    iterations = 0
    if method == 'dbscan':
        labels = DBSCAN(eps=eps, min_samples=minpts).fit_predict(X)
    elif method in ('single', 'ward'):
        labels = cut_tree(linkage(X, method=method), n_clusters=k).ravel()
    else:
        weights = np.ones(n)
        keep = np.ones(n, dtype=bool)
        prior = None
        if '1' in active or '3' in active:
            radius, relative = local_scale(X, neighbors)
            density = 1 / radius
            if '1' in active:
                prior = (density / density.max()) ** alpha
            if '3' in active:
                # M3：孤立点拒分；其余稀疏点有较小但非零的影响。
                keep = relative >= 1 / cutoff
                weights = np.clip(relative, .1, 1) ** 2
        ids = np.flatnonzero(keep)
        if len(ids) < k:
            raise ValueError('保留的样本比目标簇数少，请提高噪声阈值或降低 K')
        if method in ('plus', 'spectral'):
            prior = np.ones(n)
        train = X
        if '4' in active:
            vectors, links = spectral_space(X[ids], k, neighbors, weights[ids], trace)
            embedding = np.zeros((n, k))
            embedding[ids] = vectors
            train = embedding
            edges = [(int(ids[i]), int(ids[j]), float(w)) for i, j, w in links]

        if method == 'spectral':
            # 与改良二分K-Means 共用噪声识别和构图规则，最后改用非加权的 K-Means++。
            weights.fill(1.)

        def lloyd(rows, groups, record=False):
            """多次重启，仅保留最终目标最小的那一轮的真实轨迹。"""
            nonlocal iterations
            Z, A, w = train[rows], X[rows], weights[rows]
            best = None
            for _ in range(restarts):
                start = initialize(Z, groups, rng, None if prior is None else prior[rows])
                centers = Z[start]
                paths = [A[start]] if trace else []
                history = []
                previous = None
                for _ in range(100):
                    dist = cdist(Z, centers, 'sqeuclidean')
                    z = np.argmin(dist, axis=1)
                    counts = np.bincount(z, minlength=groups)
                    for empty in np.flatnonzero(counts == 0):
                        # 只从至少有两个成员的簇迁移最难解释的点，避免再次造空簇。
                        losses = w * dist[np.arange(len(z)), z]
                        row = np.argmax(np.where(counts[z] > 1, losses, -1))
                        counts[z[row]] -= 1
                        z[row] = empty
                        counts[empty] += 1
                    if previous is not None and np.array_equal(z, previous):
                        break
                    iterations += 1
                    if record:
                        original = np.full(n, -1)
                        original[rows] = z
                    if record and not history:
                        history.append(dict(labels=original, centers=A[start], paths=[], split=None,
                                            cost=float(w @ dist[np.arange(len(z)), z])))
                    masks = [z == j for j in range(groups)]
                    centers = np.array([mean(Z[g], w[g]) for g in masks])
                    delta = Z - centers[z]
                    loss = float(w @ np.einsum('ij,ij->i', delta, delta))
                    if trace:
                        paths.append(centers if train is X else np.array([mean(A[g], w[g]) for g in masks]))
                    if record:
                        history.append(dict(labels=original, centers=paths[-1], paths=[], split=None, cost=loss))
                    previous = z
                if best is None or loss < best.cost:
                    best = Partition(z, loss, list(np.swapaxes(paths, 0, 1)) if trace else [])
                    best_history = history
            if record:
                for t, frame in enumerate(best_history):
                    frame['paths'] = [path[:t+1] for path in best.paths]
                steps.extend(best_history)
            return best

        if method in ('km', 'plus', 'spectral'):
            labels = np.full(n, -1)
            labels[ids] = lloyd(ids, k, trace).labels
        elif method in ('bisect', 'route'):
            labels = np.full(n, -1)
            labels[ids] = 0
            leaves = [ids]
            losses = [cost(train[ids], weights[ids])]
            trials = {}

            def snapshot(split, paths):
                if trace:
                    centers = np.array([mean(X[g], weights[g]) for g in leaves])
                    steps.append(dict(labels=labels.copy(), centers=centers, split=split,
                                      paths=paths, cost=sum(losses)))

            snapshot(None, [])
            while len(leaves) < k:
                choices = [j for j, g in enumerate(leaves) if len(g) >= 2]
                if '2' in active:
                    # M2：未改变的叶子复用试分结果，每步选择全局加权 SSE 降幅最大的切分。
                    for j in choices:
                        if j not in trials:
                            trials[j] = lloyd(leaves[j], 2)
                    chosen = max(choices, key=lambda j: losses[j] - trials[j].cost)
                    part = trials.pop(chosen)
                else:
                    chosen = max(choices, key=losses.__getitem__)
                    part = lloyd(leaves[chosen], 2)
                rows = leaves[chosen]
                a, b = rows[part.labels == 0], rows[part.labels == 1]
                labels[b] = len(leaves)
                leaves[chosen] = a
                leaves.append(b)
                losses[chosen] = cost(train[a], weights[a])
                losses.append(cost(train[b], weights[b]))
                snapshot(chosen, part.paths)
        else:
            raise ValueError('未知算法')
    return dict(labels=labels, steps=steps, density=density, edges=edges,
                embedding=embedding, iterations=iterations or None)
