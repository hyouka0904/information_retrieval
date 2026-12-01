# Answer evaluation

- answers: `results/snapshots.jsonl`; model `qwen2.5:7b`; retriever `lexical`; scored 2026-12-01
- correct: the answer contains an `expected_answer` string, ignoring case
- abstained: the RAG answer says the retrieved documents do not contain the answer

## Summary

| group | n | correct without RAG | correct with RAG | abstained with RAG |
|---|---|---|---|---|
| all | 18 | 1/18 (6%) | 15/18 (83%) | 3 |
| type=collection | 12 | 1/12 (8%) | 9/12 (75%) | 3 |
| type=special | 6 | 0/6 (0%) | 6/6 (100%) | 0 |
| lang=en | 16 | 1/16 (6%) | 15/16 (94%) | 1 |
| lang=zh | 2 | 0/2 (0%) | 0/2 (0%) | 2 |

Answers not in the language of the question: without RAG 7/18, with RAG 2/18 (an English prompt answered in Chinese, or the reverse; marked † below).

## Per prompt

| id | type | lang | expected | without RAG | with RAG | expected doc rank | cited | cites expected doc |
|---|---|---|---|---|---|---|---|---|
| P01 | special | en | BLUE-HERON-7 | ✗ † | ✓ | 1 | [1], [2] | ✓ |
| P02 | special | en | BLUE-HERON-7 | ✗ | ✓ | 1 | [1], [2] | ✓ |
| P03 | special | en | AMBER-LYNX-3 | ✗ † | ✓ | 1 | [1], [2] | ✓ |
| P04 | special | en | AMBER-LYNX-3 | ✗ | ✓ | 1 | [1], [2] | ✓ |
| P05 | special | en | March 14 | ✗ | ✓ | 1 | [1], [2] | ✓ |
| P06 | special | en | March 14 | ✗ | ✓ | 1 | [1], [2] | ✓ |
| P07 | collection | en | Prince Albert | ✗ | ✓ | 2 | [1], [2], [3] | ✓ |
| P08 | collection | en | Austell | ✗ † | ✓ | 1 | [1] | ✓ |
| P09 | collection | en | Rednano Locate | ✗ † | ✓ | 1 | [1] | ✓ |
| P10 | collection | en | December 8 / Dec 8 / 8 December / 8 Dec / 2008-12-08 | ✗ | ✓ | 5 | [1], [2], [3], [4], [5] | ✓ |
| P11 | collection | en | Don Juan Beach Resort | ✗ † | ✓ | 1 | [1] | ✓ |
| P12 | collection | en | January 16 / Jan 16 / 16 January / 16 Jan | ✗ | ✓ | 1 | [1] | ✓ |
| P13 | collection | en | slow_strings_orc / slow strings orc | ✗ | ✓ | 1 | [1] | ✓ |
| P14 | collection | en | in_place_editing | ✓ † | ✓ | 1 | [1] | ✓ |
| P15 | collection | en | 50th percentile / fiftieth percentile | ✗ † | ✗ (abstained) | 1 | - | ✗ |
| P16 | collection | en | 1500 McKinney | ✗ | ✓ | 1 | [1] | ✓ |
| P17 | collection | zh | Rika's Roadhouse / Rika’s Roadhouse | ✗ | ✗ (abstained) † | - | - | ✗ |
| P18 | collection | zh | 42 | ✗ | ✗ (abstained) † | - | - | ✗ |
