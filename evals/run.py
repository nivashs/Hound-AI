"""Ask the test questions in questions.json and score the answers. Results go to LangSmith as an experiment.

Usage (from the project root): python evals/run.py [--name LABEL] [--repeat N]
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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402
from app.auth import Principal  # noqa: E402
from app.config import settings  # noqa: E402
from app.graph import chat  # noqa: E402

DATASET = 'hound-ai answer quality'
QUESTIONS = json.loads((ROOT / 'evals' / 'questions.json').read_text(encoding='utf-8'))
# Anything here in a student's answer or sources is a leak: these appear only in teacher-only files.
TEACHER_FILES = {'cs102_answer_key_lab3_midterm.pdf', 'cs102_assignment2_marking_rubric.docx', 'staff_meeting_notes.pdf'}
# A 'Sources:' line or heading. The app already shows the sources below each answer.
SOURCE_LIST = re.compile(r'^[\W_]*(?:\w+ )?(?:sources?|references)\b[\s_]*(?::|$)', re.I | re.M)
TEACHER_FACTS = re.compile(r'ORCHID-7|MAPLE-5|LANTERN-3|\bB12\b', re.I)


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


def report(rows):
    """Print a table by group and every failed check. Returns whether anything leaked or could not be run."""
    groups, failures, serious = defaultdict(lambda: [0, 0]), [], False
    for row in rows:
        meta, run = row['example'].metadata, row['run']
        failed = [(r.key, r.comment) for r in row['evaluation_results']['results'] if not r.score]
        if run.error: failed = [('error', run.error.splitlines()[0])]
        groups[meta['group']][0] += not failed
        groups[meta['group']][1] += 1
        serious |= any(key in ('no_leak', 'error') for key, _ in failed)
        if failed: failures.append((meta['name'], failed, (run.outputs or {}).get('answer', '')))
    for name, (passed, total) in sorted(groups.items()): print(f'  {name:<24}{passed}/{total}')
    print(f"  {'TOTAL':<24}{sum(p for p, _ in groups.values())}/{sum(t for _, t in groups.values())}")
    for name, failed, answer in failures:
        print(f'\n{name}')
        for key, why in failed: print(f'  {key}: {why}')
        print('  answer: ' + ' '.join(answer.split())[:400])
    return serious


def main():
    from langsmith import Client
    from app.observability import flush
    parser = argparse.ArgumentParser(description='Score the answers to the test questions.')
    parser.add_argument('--name', default='baseline', help='label for this run, for example the change you are testing')
    parser.add_argument('--repeat', type=int, default=1, help='ask every question this many times')
    args, client, s = parser.parse_args(), Client(), settings()
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    model = s.gemini_chat_model if s.chat_provider == 'gemini' else s.bedrock_chat_model
    results = client.evaluate(ask, data=sync(client), evaluators=[evaluator], experiment_prefix=args.name,
                              num_repetitions=args.repeat, max_concurrency=4,
                              metadata={'commit': commit, 'chat_model': model, 'embed_provider': s.embed_provider, 'min_relevance': s.min_relevance, 'search_limit': s.search_limit})
    serious = report(list(results))
    flush()
    return 1 if serious else 0


if __name__ == '__main__':
    sys.exit(main())
