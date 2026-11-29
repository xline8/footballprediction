# Dixon-Coles demo

This demo fits the project's production Dixon-Coles model on the bundled
`sample_matches.csv`, then predicts the first fixture in its 2026/27 portion.
It prints home, draw, and away probabilities and checks that they sum to one.

Run it from the repository root with:

```text
python demo/demo_predict.py
```

The sample contains 480 Premier League matches from 2025/26 and a partial
2026/27 season. It is a small demonstration of the model path, not a
production prediction or a full-data forecast.
