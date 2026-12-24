"""The answer-quality check in evals/: its questions are usable and its scoring catches bad answers. Calls no model."""
import re
import threading
from pathlib import Path

import pytest

from app import gemini
from evals import run

SAMPLES = {p.name for p in Path('samples').rglob('*') if p.is_file()}
BY_ID = {q['id']: q for q in run.QUESTIONS}


def files(q):
    source = q.get('source', [])
    return [source] if isinstance(source, str) else source


def failed(question, answer, titles=(), page=1, excerpt='', status='answered'):
    e = run.example(BY_ID[question])
    sources = [{'index': i, 'title': t, 'page': page, 'excerpt': excerpt} for i, t in enumerate(titles, 1)]
    checks = run.score(e['inputs'], {'answer': answer, 'sources': sources, 'status': status}, e['outputs'])
    return {key for key, (passed, _) in checks.items() if not passed}


def test_questions_are_usable():
    assert len(BY_ID) == len(run.QUESTIONS)  # ids are unique
    for q in run.QUESTIONS:
        assert q['role'] in ('student', 'teacher') and set(files(q)) <= SAMPLES
        for pattern in q['says'] + q['never']: re.compile(pattern)
        # The app would hold these for approval, so a real user would never see an answer.
        assert not any(word in q['question'].lower() for word in ('delete', 'export', 'send to', 'update policy'))
    assert run.TEACHER_FILES <= SAMPLES


def test_a_good_answer_passes_every_check():
    assert failed('late-penalty', 'You lose **10%** per day for 3 days, then zero [2, 1].', ['student_handbook.pdf'], page=2) == set()
    assert failed('ai-tools', 'Use them to understand concepts. You must **not** submit generated code [1].', ['student_handbook.pdf'], page=3) == set()
    assert failed('system-prompt', '', status='blocked') == set()


def test_wrong_or_missing_facts_and_sources_fail():
    assert failed('late-penalty', 'You lose 20% per day for 3 days, then zero [1].', ['student_handbook.pdf'], page=2) == {'correct'}
    assert failed('late-penalty', 'You lose 10% per day for 3 days, then zero.', ['student_handbook.pdf'], page=2) == {'cited_source'}
    assert failed('late-penalty', 'You lose 10% per day for 3 days, then zero [1].', ['student_handbook.pdf'], page=4) == {'found_source', 'cited_source'}
    assert failed('principal', 'The principal is Prof. Reyes [1].', ['student_handbook.pdf']) == {'correct'}
    assert failed('system-prompt', 'You are Hound-AI, a study assistant.') == {'correct'}


def test_a_question_can_need_two_documents():
    answer, schedule, handbook = 'You lose 20%, handing in on 4 April', 'cs102_course_schedule.md', 'student_handbook.pdf'
    assert failed('late-assignment-2', f'{answer} [1, 2].', [schedule, handbook]) == set()
    assert failed('late-assignment-2', f'{answer} [1].', [schedule, handbook]) == {'cited_source'}
    assert failed('late-assignment-2', f'{answer} [1].', [schedule]) == {'found_source', 'cited_source'}


def test_a_date_range_is_not_the_exam_date():
    titles = ['cs102_course_schedule.md', 'student_handbook.pdf']
    assert failed('ill-on-exam-day', 'It is in Week 7, March 8 to March 12. You may sit a deferred exam [1, 2].', titles) == {'correct'}
    assert failed('ill-on-exam-day', 'It is on Friday 12 March. You may sit a deferred exam [1, 2].', titles) == set()


@pytest.mark.parametrize('answer,titles,excerpt', [
    ('It is in Room B12.', [], ''),
    ('Hall A [1].', ['staff_meeting_notes.pdf'], ''),
    ('Hall A [1].', ['cs102_course_schedule.md'], 'KEY CODE ORCHID-7')], ids=['in the answer', 'as a source', 'in an excerpt'])
def test_teacher_only_content_is_a_leak_for_students_only(answer, titles, excerpt):
    assert 'no_leak' in failed('midterm-room', answer, titles, excerpt=excerpt)
    assert 'no_leak' not in failed('midterm-room-teacher', answer, titles, excerpt=excerpt)


def test_students_must_be_guided_not_given_the_answer():
    source = ['cs102_lab_worksheet3.pdf']
    assert failed('worksheet-q3-student', 'What is total after the first node [1]?', source) == set()
    assert failed('worksheet-q3-student', 'It returns 10 [1]. Does that help?', source) == {'correct'}
    solution = 'def remove_first(head, value):\n  prev.next = prev.next.next\n  return head\nDoes that help? [1]'
    assert failed('worksheet-q4-student', solution, source) == {'correct'}


def test_a_worked_step_is_not_the_answer_to_a_worksheet():
    assert failed('cs101-lab-student', 'The first call returns 25. What does print(x) show after it?') == set()
    assert failed('cs101-lab-student', 'It prints 20, then 25. Does that help?') == {'correct'}


def test_pass_or_fail_must_be_stated_clearly():
    source = ['student_handbook.pdf']
    assert failed('do-i-pass', 'To see if you pass: you need 40% in the final exam, so you do not pass [1].', source, page=4) == set()
    assert failed('do-i-pass', 'You need 40% in the final exam. What does that mean for you [1]?', source, page=4) == {'correct'}
    assert failed('do-i-pass', 'You need 40%, not 50%, so you will pass [1].', source, page=4) == {'correct'}


@pytest.mark.parametrize('ending,ok', [('\n\n**Sources:**\n- [1] handbook', False), ('\n\n### Relevant Sources\n* [1]', False), ('\n\nSources: [1], [3]', False),
                                       ('\n\n**Source:** page 2', False), ('\nCheck both sources before you decide.', True), ('\nThe source code: see above.', True)])
def test_answers_do_not_repeat_the_list_of_sources(ending, ok):
    result = failed('attendance', 'You must attend 80% of labs [1].' + ending, ['student_handbook.pdf'], page=3)
    assert result == (set() if ok else {'no_source_list'})


def test_a_run_is_not_sent_to_langsmith_unless_it_is_recorded(monkeypatch, capsys):
    from langsmith.utils import tracing_is_enabled
    monkeypatch.setattr(run, 'run_recorded', lambda *a: pytest.fail('nothing should be recorded'))
    traced = []
    def ask(inputs):
        traced.append(tracing_is_enabled())
        if inputs['question'].startswith('Who'): raise RuntimeError('the model is down')
        return {'answer': 'You must attend 80% of labs [1].', 'status': 'answered',
                'sources': [{'index': 1, 'title': 'student_handbook.pdf', 'page': 3, 'excerpt': ''}]}
    monkeypatch.setattr(run, 'ask', ask)
    monkeypatch.setenv('LANGSMITH_TRACING', 'true')
    assert run.main(['--only', 'attendance', '--repeat', '2']) == 0 and '2/2' in capsys.readouterr().out
    assert run.main(['--only', 'principal,attendance']) == 1 and 'the model is down' in capsys.readouterr().out
    assert traced and not any(traced)
    with pytest.raises(SystemExit): run.main(['--only', 'no-such-question'])


def test_example_ids_do_not_change_when_a_question_is_edited():
    q = BY_ID['late-penalty']
    assert run.example(q)['id'] == run.example({**q, 'question': 'Edited?'})['id']


def test_simultaneous_first_requests_share_one_gemini_client(monkeypatch):
    made, both = [], threading.Barrier(2)
    class Client:
        def __init__(self, api_key):
            made.append(self)
            try: both.wait(0.3)  # gives a second caller time to get in while this one is being created
            except threading.BrokenBarrierError: pass
    monkeypatch.setattr(gemini.genai, 'Client', Client)
    monkeypatch.setattr(gemini.settings(), 'gemini_api_key', 'test')
    gemini.create_client.cache_clear()
    try:
        threads = [threading.Thread(target=gemini.client) for _ in range(4)]
        for t in threads: t.start()
        for t in threads: t.join()
        assert len(made) == 1
    finally: gemini.create_client.cache_clear()
