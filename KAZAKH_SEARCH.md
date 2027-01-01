# Why Taza outranked Kostanay

[Architecture](architecture.svg) · [Before](kk_before.json) · [After](kk_after.json) · [Evaluation code](evaluate_kk.py)

A user looking for `Қостанай қаласы` (the city of Kostanay) got Taza, Morocco. The most useful clue was in the alias field. Taza has the Kazakh alias `Таза қаласы`. The lexical retriever joins query terms with OR, so a match on the generic word for “city” qualified even if the name was absent. The old local Hybrid ranking missed Kostanay in the top ten. Scoring only the first 16 candidates with a cross-encoder cannot recover a city outside that window.

## A narrow rule before reranking

1. Run the standard retrievers. Hybrid combines reciprocal ranks with a constant of 12.
2. Preserve explicit capital matches. Otherwise, check for one Cyrillic name token followed by `қаласы`, allowing case changes and final punctuation.
3. Look for the name token in the GeoNames title and alias columns using SQLite FTS5. Stop at two matches. Pin only a unique result. Leave ambiguous or absent names to the existing ranker.
4. Adaptive can return the pinned match without running the model. Explicit Rerank preserves the pinned item and scores the rest of its window. The two raw retrieval modes bypass the rule.

Removing the suffix from every query would also change how longer questions and ambiguous names are handled. This narrower rule leaves those requests alone. It matches a token within a field, so a unique token in a longer alias can still lead to a false positive.

## Paired local results

Each of 39 Kazakh queries has one expected GeoNames ID. The table counts exact ID hits. A missing ID in the first ten results is recorded as `null`. The local baseline used the code at [635cbd0](https://github.com/zhukaaaaaa/atlas-retrieval/tree/635cbd04fa1c5ed9b24f8c49180f4e7d7a77fd1c). Both runs used the same local index and model files.

| Mode | First, before → after | Top ten, before → after | First on 12 suffix queries |
|---|---:|---:|---:|
| Hybrid | 25 → 33 | 31 → 37 | 4 → 12 |
| Adaptive | 31 → 36 | 32 → 37 | 7 → 12 |
| Rerank | 26 → 31 | 32 → 37 | 7 → 12 |

Hybrid recovered six previously missing cities and promoted Atyrau from seventh and Cape Town from second. All 27 other queries kept the same target rank in each mode. Adaptive still missed first place for `Ыстанбұл Түркия`, `Александрия Мысыр` and `Үрімші Қытай`. These queries pair a name with a country. A useful next experiment would compare country-aware matching against the current retrievers on fresh examples, including cities that share a name.

The sample combines 15 [development examples](evaluate_rerank.py) and 24 [previously evaluated cities](city_holdout.tsv). The rule was designed after inspecting failures. These numbers measure regression performance on known examples. They cannot predict accuracy on new traffic. Public EC2 results can differ because the hosted index contains only city records and uses a separate model build.

## Repeat the check

Follow [local setup](README.md#run-locally) through index creation. From the repository root, run

```sh
python rerank_model.py
python -m unittest
python evaluate_kk.py
```

Compare `kk_run.json` with the two linked snapshots by query and target. The evaluator calls the model directly, without HTTP, batching or Redis. To replicate the baseline, copy the evaluator to the earlier checkout and reuse an identical index and weights. Avoid comparing wall-clock timings across machines.
