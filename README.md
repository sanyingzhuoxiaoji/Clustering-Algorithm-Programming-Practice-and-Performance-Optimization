# ClusterLab · 聚类算法编程实践与性能优化

这个项目以 **二分 K-Means** 为主线，比较两种分裂策略：优先拆分误差最大的簇，还是优先拆分能让总误差下降最多的簇？在此基础上，**改良二分K-Means** 引入密度信息和近邻图，处理噪声、稀疏桥接点和非凸结构。

仓库包含可运行的 Windows 程序、源代码和 10 组 CSV 测试样例。

## 直接运行

1. [下载 ClusterLab.exe](https://github.com/sanyingzhuoxiaoji/Clustering-Algorithm-Programming-Practice-and-Performance-Optimization/raw/main/dist/ClusterLab.exe)（Windows x64，约 58 MiB）。已下载仓库的用户可直接双击 `dist\ClusterLab.exe`。
2. 程序会在默认浏览器中打开本地页面。样例已打包，无须另装 Python 或单独下载 CSV。
3. 在「过程回放」选择样例和算法，点击「运行聚类」。右侧同时展示所有适用图表，从第一步自动播放，到最后一步停止。暂停、拖动进度条或调整速度时，所有过程图同步更新。只有最终结果的算法直接展示结果。使用右上角「退出程序」关闭本地服务。

**第一次建议看双月牙。** 在「对比实验」选择「算法对比」和「双月牙」，点击「开始实验」。对比二分 K-Means 和改良二分K-Means，观察哪种方法能沿月牙轮廓分组。回到「过程回放」，选择相同样例和「改良二分K-Means」，只关闭「近邻图谱嵌入」后重新运行，观察 M4 对分组的影响。

## 算法与改进

共 8 种方法：K-Means、K-Means++、二分 K-Means、改良二分K-Means、DBSCAN、单链接层次聚类、Ward 层次聚类、谱聚类。

普通二分从一个簇开始，每轮选择簇内误差平方和（SSE）最大的可分簇，用 K-Means 将其拆成两个子簇，直到达到目标簇数 K。改良二分K-Means 的四个模块可分别开关：

| 模块 | 做法 | 适合观察的样例 |
| --- | --- | --- |
| M1 密度感知初始化 | 结合局部密度和到已有中心的距离选初始中心，降低孤立点被选中的机会 | 带噪声团簇 |
| M2 最大分裂收益 | 试分各候选簇，比较父簇 SSE 减去两个子簇 SSE 的差值，选择收益最大的方案 | 大小不均的团簇 |
| M3 密度加权与噪声识别 | 降低稀疏点的权重，将超过阈值的离群点标为 `-1` | 稀疏桥接、随机噪声 |
| M4 近邻图谱嵌入 | 用局部邻接关系构图，先求谱坐标，再在谱空间进行二分 | 双月牙、圆盘与圆环、三层同心圆 |

谱聚类对照与启用全部模块的改良二分K-Means 使用相同的噪声判定和构图规则，最后改用 K-Means++ 直接划分为 K 个簇，便于比较直接划分与递归二分。DBSCAN 和两种层次聚类使用 scikit-learn 实现。

## 样例与图表

| 想观察的问题 | 样例文件 | 样本数（依次） |
| --- | --- | --- |
| 团簇分离、密度差异、规模差异 | [blobs](sample/blobs.csv)、[density](sample/density.csv)、[unequal](sample/unequal.csv) | 300、320、340 |
| 随机噪声、稀疏桥接 | [noisy](sample/noisy.csv)、[bridge](sample/bridge.csv) | 345、324 |
| 双月牙、圆盘与圆环、三层同心圆 | [moons](sample/moons.csv)、[circles](sample/circles.csv)、[rings](sample/rings.csv) | 320、400、420 |
| 多维特征与 PCA 投影 | [Iris](sample/iris.csv)（4 维）、[Wine](sample/wine.csv)（13 维） | 150、178 |

CSV 最后一列为真实标签，只用于评价和展示，不参与聚类。合成样例中注入的噪声点和桥接点标为 `-1`。二维样例使用原坐标；Iris 和 Wine 先对特征做标准化，再聚类。PCA 用于展示，不替代聚类输入。

「过程回放」提供 11 种视图，按算法、数据维度和可用结果自动排列。点击任意图表可放大查看并导出 SVG，按 Esc 返回总览。局部密度、近邻图、最终轮廓系数和真实分组是固定参考图，不随回放改变。

- **看分裂过程**：散点与质心轨迹、分裂树、聚类热力图、训练 SSE 曲线。分裂树记录二分算法实际拆分的顺序，横向距离不表示簇间距离。
- **看簇的特征**：雷达图、三维 PCA 投影、真实标签图。高维样例的二维散点也使用 PCA，同一次回放的坐标轴保持不变。
- **看分组依据和质量**：局部密度、近邻图、谱嵌入、最终轮廓系数图。

## 对比实验与指标

「对比实验」支持算法对比、模块消融，以及噪声比例、桥接点数量、数据规模三种参数扫描。算法对比和消融使用固定 CSV；扫描按档位生成数据，同一档位的各算法使用相同样本。批量实验使用样例建议的 K 和 Eps，其他参数来自过程页。重复次数可设为 1–20 次，随机种子逐次递增，展示首轮散点和指标均值、总体标准差。

| 问题 | 指标 | 解读 |
| --- | --- | --- |
| 主体分组是否正确？ | ARI、NMI | 越高越好。只排除真实标签为 `-1` 的点；被算法误判为噪声的正常点仍参与评价 |
| 是否识别出噪声？ | 噪声 F1、覆盖率、噪声点数 | F1 越高越好；覆盖率是被分到有效簇的样本比例。没有真实噪声时不计算 F1 |
| 簇是否紧凑、分离？ | 轮廓系数、CH、DB、原空间 SSE | 前两项越高越好，DB 越低越好。排除预测噪声后计算，比较时同时看覆盖率；SSE 还受 K 影响 |
| 计算成本如何？ | 迭代次数、用时、峰值内存 | 峰值为求解期间可追踪的内存分配，不是整个程序的常驻内存 |

注意区分两种 SSE：过程曲线记录训练目标，启用 M3 或 M4 时可能是加权或谱空间误差；结果表的 SSE 在聚类前的特征空间计算。`—` 表示指标不适用，不是 0。

**导出结果**：SVG 保存当前图表；过程页 CSV 包含特征、真实标签、各步分组、最终标签和轮廓系数，对比页 CSV 保存逐次实验记录。EXE 版默认保存到程序旁的 `导出` 文件夹，页面会显示完整路径。

## 源码入口

| 文件 | 作用 |
| --- | --- |
| [src/engine.py](src/engine.py) | K-Means 迭代、二分策略、密度估计、谱嵌入和过程记录 |
| [src/lab.py](src/lab.py) | 实验入口、预处理、指标计算与 PCA 投影 |
| [src/data.py](src/data.py) | 样例目录、CSV 读取和数据生成 |
| [src/app.py](src/app.py) | 本地服务、浏览器启动和文件导出 |
| [src/index.html](src/index.html)、[app.js](src/app.js)、[style.css](src/style.css) | 页面、参数控制和回放交互 |
| [src/plots.js](src/plots.js)、[experiments.js](src/experiments.js) | SVG 绘图、批量实验和统计展示 |
| [src/checks.py](src/checks.py) | 算法与样例自动化检查 |

### 从源码运行或重新打包

仅阅读代码或运行 EXE 可跳过本节。开发环境使用 Windows x64、Python 3.13。在项目根目录打开命令提示符：

```bat
python -m venv build\env
build\env\Scripts\python.exe -m pip install -r requirements.txt
build\env\Scripts\python.exe src\app.py
```

退出程序后，运行 `build\env\Scripts\python.exe src\checks.py` 执行检查。需要重新生成可执行文件时运行 [build.cmd](build.cmd)，脚本会安装 [固定版本依赖](requirements.txt)，将前端资源和样例一并打包到 `dist\ClusterLab.exe`。
