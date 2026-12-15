from eval.run_eval import results_match, run


def test_comparator():
    assert results_match([[1248]], [[1248]], False)
    assert results_match([["Delhi", 100.0]], [["Delhi", 100.2], ["Agra", 50]], False)  # top-1 vs top-5
    assert results_match([["a", 1], ["b", 2]], [["b", 2], ["a", 1]], False)
    assert not results_match([["a", 1], ["b", 2]], [["b", 2], ["a", 1]], True)
    assert not results_match([["a", 1]], [], False)
    assert not results_match([[10]], [[12]], False)


def test_offline_rules_accuracy():
    summary = run(use_ai=False, verbose=False)
    assert summary["accuracy"] >= 0.85, [r for r in summary["results"] if not r["ok"]]
