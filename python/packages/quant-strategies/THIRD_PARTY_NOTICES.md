# Third-party notices

`alpha158.py` independently reimplements a small subset of factor equations observed in Microsoft Qlib's `Alpha158` loader at commit `54355232463878d2eebb91fe0ee5fa7fa1f5976c`.

Qlib is MIT licensed. This package does not import Qlib, copy its runtime, download its data, or claim compatibility with the complete Alpha158 feature set. The equations are research inputs only and start with no crypto validation or deployment approval.

`rl/__init__.py` is an independent implementation of the tabular algorithm described by Hado van Hasselt in 2010. FinRL-X and ElegantRL were reviewed for their target-weight and value-estimation interfaces. The local implementation and replay use the project's own source and market data contracts. [Double Q-learning](https://proceedings.neurips.cc/paper_files/paper/2010/hash/091d584fced301b442654dd8c23b3fc9-Abstract.html) · [Pinned upstream review](../../../docs/research/github-repository-audit.md)
