"""在 src 下运行 python checks.py：验证聚类几何、分裂轨迹与各样例。"""
import unittest
import numpy as np
from lab import run, METHODS
from data import CATALOG, load


class Clustering(unittest.TestCase):
    def test_routes(self):
        for key, (_, k, eps) in CATALOG.items():
            with self.subTest(key=key):
                X, truth, names = load(key)
                self.assertEqual(X.shape, (len(truth), len(names)))
                result = run(dict(key=key, method='route', k=k, eps=eps))
                steps = result['steps']
                self.assertEqual(len(steps), k)
                for size, frame in enumerate(steps, 1):
                    labels = np.asarray(frame['labels'])
                    self.assertEqual(set(labels[labels >= 0]), set(range(size)))
                    if size > 1:
                        before = np.asarray(steps[size - 2]['labels'])
                        self.assertTrue(np.all(before[labels != before] == frame['split']))
                        self.assertLessEqual(frame['cost'], steps[size - 2]['cost'] + 1e-7)
                stats = result['metrics']
                if key in ('bridge', 'noisy'):
                    self.assertGreater(stats['f1'], .45)
                if key in ('moons', 'circles', 'rings', 'blobs', 'bridge'):
                    self.assertGreater(stats['ari'], .80)
                    self.assertGreater(stats['coverage'], .75)
                print(key, 'ARI %.3f / coverage %.3f' % (stats['ari'], stats['coverage']))

    def test_baselines(self):
        for method in METHODS:
            with self.subTest(method=method):
                r = run(dict(key='blobs', method=method, seed=17, n=130, compact=True))
                self.assertEqual(len(r['xy']), len(r['labels']))
                if method in ('plus', 'bisect', 'ward'):
                    self.assertGreater(r['metrics']['ari'], .85)

    def test_all_noise(self):
        r = run(dict(key='blobs', method='dbscan', eps=.00001, minpts=10))
        self.assertEqual(r['metrics']['coverage'], 0)
        self.assertIsNone(r['metrics']['sil'])

    def test_ablation(self):
        for mods in ('', '1', '12', '123', '1234', '234', '134', '124'):
            r = run(dict(key='bridge', method='route', modules=mods, n=140, bridges=7))
            self.assertEqual(r['embedding'] is not None, '4' in mods)
            self.assertEqual(len(r['steps']), CATALOG['bridge'][1])


if __name__ == '__main__':
    unittest.main()
