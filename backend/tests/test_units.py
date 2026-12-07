from app.services import calibration, mastery, path
from app.services.baseline import keyword_coverage, top_keywords
from app.services.chunking import chunk_text, learning_objectives


def test_chunking_splits_on_paragraph_boundaries():
    text = "\n\n".join(["a" * 400, "b" * 400, "c" * 100])
    assert len(chunk_text(text, 700)) == 2


def test_learning_objectives_preserve_sentence_content_and_cap_granularity():
    passage = "First process happens. Second process follows. Third result appears. Fourth step matters. Fifth conclusion remains."

    objectives = learning_objectives(passage)

    assert len(objectives) == 4
    assert "First process happens." in objectives[0]
    assert "Fifth conclusion remains." in objectives[-1]
    assert " ".join(objectives) == passage


def test_keyword_coverage_bounds_and_stemming():
    kws = ["chloroplast", "chlorophyll"]
    assert keyword_coverage("Chloroplasts hold chlorophyll", kws) == 1.0
    assert keyword_coverage("no idea", kws) == 0.0
    assert keyword_coverage("anything", []) == 0.0


def test_top_keywords_prefers_distinctive_terms():
    chunks = ["calvin cycle rubisco sugar", "light reactions thylakoid sugar"]
    assert "rubisco" in top_keywords(chunks[0], chunks, 3)


def test_mastery_moves_with_evidence_and_uncertainty_shrinks():
    a, b = 1.0, 1.0
    u0 = mastery.uncertainty(a, b)
    for _ in range(4):
        a, b = mastery.update(a, b, 1.0, 0.5)
    assert mastery.mean(a, b) > 0.75 and mastery.uncertainty(a, b) < u0


def test_harder_questions_count_more():
    easy = mastery.update(1, 1, 1.0, 0.1)
    hard = mastery.update(1, 1, 1.0, 0.9)
    assert mastery.mean(*hard) > mastery.mean(*easy)


def test_calibration_shrinks_toward_observed():
    assert calibration.shrink(0.2, []) == 0.2
    assert calibration.shrink(0.2, [0.0] * 12) > 0.6  # "easy" question everyone fails -> harder


def _c(i, m, u, n, low=0):
    return path.ObjectiveView(i, i, f"objective-{i}", i, m, u, n, low)


def test_path_rules():
    assert path.decide_next([_c(1, 0.5, 0.3, 0)])["action"] == "question"
    assert path.decide_next([_c(1, 0.2, 0.2, 2, low=2)])["action"] == "review"
    assert path.decide_next([_c(1, 0.9, 0.1, 3)])["action"] == "complete"
    d = path.decide_next([_c(1, 0.9, 0.1, 3), _c(2, 0.3, 0.2, 1)])
    assert d["objective_id"] == 2 and d["concept_id"] == 2 and d["reasons"]


def test_path_selects_weak_objective_within_the_same_concept():
    objectives = [
        path.ObjectiveView(11, 1, "Photosynthesis: light capture", 1, 0.8, 0.1, 2, 0),
        path.ObjectiveView(12, 1, "Photosynthesis: carbon fixation", 1, 0.3, 0.2, 1, 0),
    ]

    decision = path.decide_next(objectives)

    assert decision["action"] == "question"
    assert decision["objective_id"] == 12
    assert decision["concept_id"] == 1
