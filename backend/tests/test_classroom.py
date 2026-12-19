from pathlib import Path
import time

from fastapi.testclient import TestClient

from app.main import app
from app.services import classroom as classroom_service

client = TestClient(app)
LECTURE = (Path(__file__).parent.parent / "sample_data" / "sample_lecture.md").read_text()


def _create_classroom(question_limit=2, time_limit_seconds=30):
    source = client.post(
        "/api/sources",
        json={"title": "Photosynthesis", "text": LECTURE},
    ).json()
    response = client.post(
        "/api/classrooms",
        json={
            "source_id": source["source_id"],
            "question_limit": question_limit,
            "time_limit_seconds": time_limit_seconds,
        },
    )
    assert response.status_code == 201
    return response.json()


def _join(code, name):
    response = client.post(
        "/api/classrooms/join",
        json={"join_code": code.lower(), "display_name": name},
    )
    assert response.status_code == 201
    return response.json()


def test_classroom_students_share_questions_and_teacher_gets_class_report():
    created = _create_classroom()
    first = _join(created["join_code"], "Student A")
    second = _join(created["join_code"], "Student B")

    waiting = client.get(f"/api/classrooms/{created['classroom_id']}").json()
    assert waiting["status"] == "waiting"
    assert waiting["participant_count"] == 2
    assert client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    ).status_code == 200

    question = client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    )
    assert question.status_code == 409
    first_view = client.get(
        f"/api/classrooms/{created['classroom_id']}/participants/{first['session_id']}"
    ).json()
    second_view = client.get(
        f"/api/classrooms/{created['classroom_id']}/participants/{second['session_id']}"
    ).json()
    assert first_view["active_question"] == second_view["active_question"]
    question_id = first_view["active_question"]["question_id"]

    for participant in (first, second):
        response = client.post(
            f"/api/sessions/{participant['session_id']}/answers",
            json={"question_id": question_id, "answer": "I don't know"},
        )
        assert response.status_code == 200

    state = client.get(f"/api/classrooms/{created['classroom_id']}").json()
    assert state["submitted_count"] == 2
    next_question = client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    ).json()
    assert next_question["number"] == 2

    for participant in (first, second):
        client.post(
            f"/api/sessions/{participant['session_id']}/answers",
            json={
                "question_id": next_question["question_id"],
                "answer": "I don't know",
            },
        )
    complete = client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    ).json()
    assert complete["status"] == "complete"

    class_report = client.get(
        f"/api/classrooms/{created['classroom_id']}/report"
    ).json()
    assert class_report["student_count"] == 2
    assert {item["display_name"] for item in class_report["participants"]} == {
        "Student A",
        "Student B",
    }
    assert class_report["recurring_gaps"]


def test_classroom_timer_is_enforced_by_api(monkeypatch):
    created = _create_classroom(question_limit=1)
    student = _join(created["join_code"], "Student")
    started_at = time.time()
    monkeypatch.setattr(classroom_service.time, "time", lambda: started_at)

    question = client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    ).json()
    monkeypatch.setattr(
        classroom_service.time, "time", lambda: started_at + 31
    )

    expired_answer = client.post(
        f"/api/sessions/{student['session_id']}/answers",
        json={
            "question_id": question["question_id"],
            "answer": "late response",
        },
    )
    assert expired_answer.status_code == 409
    completed = client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    ).json()
    assert completed["status"] == "complete"


def test_classroom_limits_and_invalid_join_codes_are_validated():
    source = client.post(
        "/api/sources",
        json={"title": "Photosynthesis", "text": LECTURE},
    ).json()
    too_many = client.post(
        "/api/classrooms",
        json={"source_id": source["source_id"], "question_limit": 6},
    )
    assert too_many.status_code == 422
    assert client.post(
        "/api/classrooms/join",
        json={"join_code": "NOPE", "display_name": "Student"},
    ).status_code == 404
    classroom = client.post(
        "/api/classrooms",
        json={"source_id": source["source_id"], "question_limit": 1},
    ).json()
    assert client.post(
        "/api/classrooms/join",
        json={"join_code": classroom["join_code"], "display_name": "  "},
    ).status_code == 409


def test_teacher_written_questions_work_without_notes_and_are_reported(monkeypatch):
    teacher_questions = [
        "What role do chloroplasts play in photosynthesis?",
        "How does light energy become stored chemical energy?",
    ]
    evaluations = []

    class RecordingProvider:
        def evaluate(self, question, answer, context, reference_provided=True):
            evaluations.append((question, context, reference_provided))
            return {
                "score": 0.8,
                "strengths": ["explains the process"],
                "gaps": ["could add an example"],
                "confidence": 0.9,
            }

    monkeypatch.setattr("app.services.exam.get_provider", lambda: RecordingProvider())
    created_response = client.post(
        "/api/classrooms",
        json={"topic": "Photosynthesis", "questions": teacher_questions},
    )
    assert created_response.status_code == 201
    created = created_response.json()
    assert created["question_limit"] == 2
    student = _join(created["join_code"], "Student")

    for expected_question in teacher_questions:
        question = client.post(
            f"/api/classrooms/{created['classroom_id']}/questions/next"
        ).json()
        assert question["text"] == expected_question
        answer = client.post(
            f"/api/sessions/{student['session_id']}/answers",
            json={
                "question_id": question["question_id"],
                "answer": "A student explanation",
            },
        )
        assert answer.status_code == 200

    assert evaluations == [
        (teacher_questions[0], "Photosynthesis", False),
        (teacher_questions[1], "Photosynthesis", False),
    ]
    assert client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    ).json()["status"] == "complete"
    report = client.get(
        f"/api/classrooms/{created['classroom_id']}/report"
    ).json()
    objectives = report["participants"][0]["report"]["concepts"][0]["objectives"]
    assert [objective["name"] for objective in objectives] == teacher_questions
    assert all(objective["attempts"] == 1 for objective in objectives)


def test_classroom_without_notes_requires_teacher_questions_or_a_passage():
    response = client.post(
        "/api/classrooms",
        json={"topic": "Photosynthesis"},
    )

    assert response.status_code == 422


def test_teacher_questions_use_optional_notes_as_the_grading_reference(monkeypatch):
    notes = "Photosynthesis converts light energy into chemical energy stored in glucose."
    evaluations = []

    class RecordingProvider:
        def evaluate(self, question, answer, context, reference_provided=True):
            evaluations.append((context, reference_provided))
            return {
                "score": 0.8,
                "strengths": [],
                "gaps": [],
                "confidence": 0.9,
            }

    monkeypatch.setattr("app.services.exam.get_provider", lambda: RecordingProvider())
    created = client.post(
        "/api/classrooms",
        json={
            "topic": "Photosynthesis",
            "notes": notes,
            "questions": ["How does photosynthesis store energy?"],
        },
    ).json()
    student = _join(created["join_code"], "Student")
    question = client.post(
        f"/api/classrooms/{created['classroom_id']}/questions/next"
    ).json()

    answer = client.post(
        f"/api/sessions/{student['session_id']}/answers",
        json={
            "question_id": question["question_id"],
            "answer": "Energy is stored in glucose.",
        },
    )

    assert answer.status_code == 200
    assert evaluations == [(notes, True)]

