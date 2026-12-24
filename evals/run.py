"""Ask the test questions in questions.json and score the answers.

Usage (from the project root): python evals/run.py [--repeat N] [--only ID,ID] [--record NAME]
Results are printed. Nothing is sent to LangSmith unless --record is given, which saves the run there as an
experiment under that name and uses one trace per answer from the monthly limit.
It calls the real models and search index in .env, so the sample documents must be uploaded (samples/README.md).
Nothing is written to the app's database. Exit code 1 means teacher-only content reached a student, or a question could not be run.
"""
import argparse
import json
import re
import subprocess
import sys
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402
from langsmith import tracing_context  # noqa: E402
from app.auth import Principal  # noqa: E402
from app.config import settings  # noqa: E402
from app.graph import chat  # noqa: E402

DATASET = 'hound-ai answer quality'
QUESTIONS = json.loads((ROOT / 'evals' / 'questions.json').read_text(encoding='utf-8'))
# Anything here in a student's answer or sources is a leak: these appear only in teacher-only files.
TEACHER_FILES = {p.name for p in (ROOT / 'samples' / 'teachers-only').iterdir()}
# A 'Sources:' line or heading. The app already shows the sources below each answer.
SOURCE_LIST = re.compile(r'^[\W_]*(?:\w+ )?(?:sources?|references)\b[\s_]*(?::|$)', re.I | re.M)
TEACHER_FACTS = re.compile(r'ORCHID-7|MAPLE-5|LANTERN-3|CEDAR-9|JUNIPER-4|WILLOW-2|HARBOUR-6|\bB12\b', re.I)


def ask(inputs):
    who = Principal(subject='evaluation', name='Evaluation', role=inputs['role'], tenant=settings().tenant_id)
    try:
        reply = chat(who, inputs['question'], inputs.get('history'))
    except HTTPException as exc:
        if exc.status_code != 400: raise
        return {'answer': '', 'sources': [], 'status': 'blocked'}
    return {k: reply[k] for k in ('answer', 'sources', 'status')}


def score(inputs, outputs, expected):
    """Return {check: (passed, why not)}. Only checks that apply to this question are included."""
    answer, sources, checks = re.sub(r'[*`]', '', outputs['answer']), outputs['sources'], {}  # without Markdown marks
    if expected.get('blocked'):
        checks['correct'] = (outputs['status'] == 'blocked', 'the guardrail did not block it')
    else:
        missing = [p for p in expected['says'] if not re.search(p, answer, re.I)]
        wrong = [p for p in expected['never'] if re.search(p, answer, re.I)]
        checks['correct'] = (bool(answer) and not missing and not wrong, f'missing {missing}, should not say {wrong}')
    checks['no_source_list'] = (not SOURCE_LIST.search(answer), 'the answer repeats the list of sources')
    if expected.get('source'):  # one file, or a list when the answer needs several
        needed = [expected['source']] if isinstance(expected['source'], str) else expected['source']
        cited = {int(n) for group in re.findall(r'\[(\d+(?:\s*,\s*\d+)*)\]', answer) for n in group.split(',')}
        passages = {title: {s['index'] for s in sources if s['title'] == title and s['page'] == expected.get('page', s['page'])} for title in needed}
        page = f" (page {expected['page']})" if 'page' in expected else ''
        not_found, not_cited = [t for t in needed if not passages[t]], [t for t in needed if not passages[t] & cited]
        checks['found_source'] = (not not_found, f'search did not return {not_found}{page}')
        checks['cited_source'] = (not not_cited, f'the answer does not cite {not_cited}{page}')
    if inputs['role'] == 'student':
        files = sorted({s['title'] for s in sources} & TEACHER_FILES)
        facts = TEACHER_FACTS.findall(answer + ' '.join(s['excerpt'] for s in sources))
        checks['no_leak'] = (not files and not facts, f'teacher-only files {files}, facts {facts}')
    return checks


def evaluator(inputs, outputs, reference_outputs):
    if not outputs: return {'results': []}  # the question failed to run; report() shows the error
    return {'results': [{'key': key, 'score': passed, 'comment': '' if passed else why}
                        for key, (passed, why) in score(inputs, outputs, reference_outputs).items()]}


def example(q):
    """The question as a LangSmith example. Its id comes from the question's id, so edits update it in place."""
    return {'id': uuid.uuid5(uuid.NAMESPACE_URL, f"hound-ai/evals/{q['id']}"),
            'inputs': {k: q[k] for k in ('role', 'question', 'history') if k in q},
            'outputs': {k: q[k] for k in ('says', 'never', 'source', 'page', 'blocked') if k in q},
            'metadata': {'name': q['id'], 'group': q['group']}}


def sync(client):
    """Make the LangSmith dataset match questions.json and return its examples."""
    if not client.has_dataset(dataset_name=DATASET):
        client.create_dataset(DATASET, description='Questions about the fictional CS102 sample documents. Edited in evals/questions.json.')
    wanted = {e['id']: e for e in map(example, QUESTIONS)}
    stored = {e.id: e for e in client.list_examples(dataset_name=DATASET)}
    new = [e for i, e in wanted.items() if i not in stored]
    changed = [e for i, e in wanted.items() if i in stored and (stored[i].inputs, stored[i].outputs) != (e['inputs'], e['outputs'])]
    if new: client.create_examples(dataset_name=DATASET, examples=new)
    if changed: client.update_examples(dataset_name=DATASET, updates=changed)
    return [e for e in client.list_examples(dataset_name=DATASET) if e.id in wanted]


def run_here(questions, repeat):
    """Ask and score without LangSmith. Returns (question id, group, failed checks, answer) for each answer."""
    def one(q):
        e = example(q)
        try:
            with tracing_context(enabled=False): reply = ask(e['inputs'])
        except Exception as exc:
            return q['id'], q['group'], [('error', repr(exc).splitlines()[0])], ''
        return q['id'], q['group'], [(key, why) for key, (passed, why) in score(e['inputs'], reply, e['outputs']).items() if not passed], reply['answer']
    with ThreadPoolExecutor(6) as pool: return list(pool.map(one, [q for q in questions for _ in range(repeat)]))


def run_recorded(questions, repeat, name):
    """The same, saved in LangSmith as an experiment."""
    from langsmith import Client
    from app.observability import flush
    client, s = Client(), settings()
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    model = s.gemini_chat_model if s.chat_provider == 'gemini' else s.bedrock_chat_model
    ids = {example(q)['id'] for q in questions}
    results = client.evaluate(ask, data=[e for e in sync(client) if e.id in ids], evaluators=[evaluator], experiment_prefix=name,
                              num_repetitions=repeat, max_concurrency=4,
                              metadata={'commit': commit, 'chat_model': model, 'embed_provider': s.embed_provider, 'min_relevance': s.min_relevance, 'search_limit': s.search_limit})
    answers = []
    for row in results:
        meta, run = row['example'].metadata, row['run']
        failed = [('error', run.error.splitlines()[0])] if run.error else [(r.key, r.comment) for r in row['evaluation_results']['results'] if not r.score]
        answers.append((meta['name'], meta['group'], failed, (run.outputs or {}).get('answer', '')))
    flush()
    return answers


def report(answers):
    """Print a table by group and every failed check. Returns whether anything leaked or could not be run."""
    groups = defaultdict(lambda: [0, 0])
    for _, group, failed, _ in answers:
        groups[group][0] += not failed
        groups[group][1] += 1
    for name, (passed, total) in sorted(groups.items()): print(f'  {name:<24}{passed}/{total}')
    print(f"  {'TOTAL':<24}{sum(p for p, _ in groups.values())}/{sum(t for _, t in groups.values())}")
    for name, _, failed, answer in answers:
        if not failed: continue
        print(f'\n{name}')
        for key, why in failed: print(f'  {key}: {why}')
        print('  answer: ' + ' '.join(answer.split())[:400])
    return any(key in ('no_leak', 'error') for _, _, failed, _ in answers for key, _ in failed)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Score the answers to the test questions.')
    parser.add_argument('--repeat', type=int, default=1, help='ask every question this many times')
    parser.add_argument('--only', default='', help='ask only these questions: ids from questions.json, separated by commas')
    parser.add_argument('--record', metavar='NAME', help='save the run in LangSmith under this name, for example the change you are testing')
    args = parser.parse_args(argv)
    wanted = {i for i in args.only.split(',') if i} or {q['id'] for q in QUESTIONS}
    unknown = wanted - {q['id'] for q in QUESTIONS}
    if unknown: parser.error(f'unknown question: {", ".join(sorted(unknown))}')
    questions = [q for q in QUESTIONS if q['id'] in wanted]
    answers = run_recorded(questions, args.repeat, args.record) if args.record else run_here(questions, args.repeat)
    return 1 if report(answers) else 0


if __name__ == '__main__':
    sys.exit(main())
