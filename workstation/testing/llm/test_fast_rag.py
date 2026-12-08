import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import agent
import llm_client
from models import ExecutionContext, ExecutionStatus
from test_knowledge_grounding import evidence
from user_context import UserContext
from workstation_common.knowledge_policy import knowledge_message
from workstation_common.language import parse_tts_request


def response(value, *, reason='stop'):
    return SimpleNamespace(done=True, done_reason=reason,
        message=SimpleNamespace(content=json.dumps(value), thinking=None))


@pytest.fixture
def dialogue(monkeypatch):
    monkeypatch.setenv('ROBOT_OPERATION_MODE', 'development')
    monkeypatch.setenv('ROBOT_KNOWLEDGE_MODE', 'development')
    contexts = []

    def make(fast_outputs, *, raw=None, planner_outputs=()):
        calls = []

        async def lookup(name, args):
            calls.append((name, args))
            return raw if raw is not None else evidence(approved=False)

        mcp = SimpleNamespace(call_tool=lookup, llm_callable_tools=[{'name': 'query_knowledge_base',
            'parameters': [{'name': 'query', 'type': 'str', 'required': True}],
            'meta': {'category': 'knowledge', 'returns_data': True}}])
        fast = AsyncMock(side_effect=fast_outputs)
        planner = Mock(side_effect=planner_outputs)
        context = UserContext(mcp, client=SimpleNamespace(chat=planner), rag_client=SimpleNamespace(chat=fast))
        contexts.append(context)
        return context, calls, fast, planner

    yield make
    for context in contexts:
        context.agent.close()


QUESTION = 'When does the test office open?'
GATE_YES = response({'answerable': True})
EXCERPT = response({'sentences': [1]})
PLANNER_ANSWER = response({'action': 'answer', 'answer': 'The planner answered.'})
APPOINTMENT = json.dumps({'text': 'Hey Charlie, sag mir, wie ich einen Termin hier bekomme.', 'lang': 'de'})
ENGLISH_TICKET = ('For an International Office open consultation, collect a waiting ticket at the InfoDesk '
    'in the ground-floor foyer of A12 before going to the IO on the third floor.')
GERMAN_TICKET = ('Für die offene Beratung im International Office holen Sie zuerst ein Warteticket am InfoDesk '
    'im Foyer des Erdgeschosses von A12 und gehen anschließend zum IO im dritten Obergeschoss.')


@pytest.mark.parametrize('use_planner', [True, False])
@pytest.mark.parametrize('local', [True, False])
async def test_direct_reply_is_spoken_once_from_current_sources(dialogue, monkeypatch, use_planner, local):
    monkeypatch.setattr(llm_client.config, 'llm_rag_answer_with_planner', use_planner)
    if local:
        monkeypatch.setenv('ROBOT_OPERATION_MODE', 'study')
    ctx, calls, fast, planner = dialogue([GATE_YES, EXCERPT] if use_planner else [EXCERPT],
        raw=evidence(approved=local))
    answer = await ctx.process('[User Visitor]: Charlie, ' + QUESTION)
    assert answer == ('My approved documents say: ' if local else '') + 'The test office opens at 09:00.'
    assert calls == [('query_knowledge_base', {'query': QUESTION})]
    assert ctx.task_history[-1].response_text == answer
    assert len(ctx.task_history[-1].steps) == 1
    planner.assert_not_called()
    requests = [call.kwargs for call in fast.await_args_list]
    expected_models = [llm_client.config.llm_rag_model]
    if use_planner:
        expected_models.append(llm_client.config.llm_model_smart)
    assert [r['model'] for r in requests] == expected_models
    assert all(r['think'] is False and 'tools' not in r and r['options']['num_predict'] == 32 for r in requests)
    payloads = [json.loads(r['messages'][-1]['content']) for r in requests]
    assert all(p == payloads[0] for p in payloads)
    assert payloads[0]['question'] == QUESTION
    assert payloads[0]['sentences']['1']['text'] == 'The test office opens at 09:00.'


async def test_german_appointment_answer_uses_german_sentence_from_bilingual_evidence(dialogue):
    raw = evidence(chunks=[{'id': 'tickets:0', 'source': 'tickets.txt', 'text': f'{ENGLISH_TICKET} {GERMAN_TICKET}'}])
    ctx, _, fast, planner = dialogue([GATE_YES, EXCERPT], raw=raw)
    answer = await ctx.process(APPOINTMENT)
    assert answer == GERMAN_TICKET
    assert parse_tts_request(json.dumps({'text': answer, 'lang': ctx.user_language})).lang == 'de'
    payload = json.loads(fast.await_args.kwargs['messages'][-1]['content'])
    assert payload['sentences'] == {'1': {'source': 'tickets.txt', 'text': GERMAN_TICKET}}
    planner.assert_not_called()


async def test_wrong_language_knowledge_reply_is_not_spoken_after_fast_path_handoff(dialogue):
    raw = evidence(chunks=[{'id': 'tickets:0', 'source': 'tickets.txt', 'text': ENGLISH_TICKET}])
    ctx, _, fast, planner = dialogue([], raw=raw,
        planner_outputs=[response({'action': 'answer', 'answer': ENGLISH_TICKET})])
    assert await ctx.process(APPOINTMENT) == knowledge_message('unsupported', 'de')
    fast.assert_not_awaited()
    planner.assert_called_once()


@pytest.mark.parametrize('fast_outputs', [
    [response({'answerable': False})],
    [GATE_YES, response({'sentences': []})],
    [GATE_YES, response({'sentences': [2]})],
    [GATE_YES, response({'sentences': [1], 'answer': 'Invented prose'})],
    [GATE_YES, response({'sentences': [1]}, reason='length')],
    [ConnectionError('model unavailable')],
])
async def test_handoff_preserves_question_and_evidence(dialogue, fast_outputs):
    ctx, calls, fast, planner = dialogue(fast_outputs, planner_outputs=[PLANNER_ANSWER])
    assert await ctx.process(QUESTION) == 'The planner answered.'
    assert len(calls) == 1 and fast.await_count == len(fast_outputs)
    planner.assert_called_once()
    request = planner.call_args.kwargs
    assert request['think'] == llm_client.config.llm_planning_think
    state = json.loads(request['messages'][-1]['content'])
    assert state['request'] == QUESTION
    assert state['current_task_results'][0]['result']['result']['chunks'] == evidence()['result']['chunks']


@pytest.mark.parametrize('question,changes,answer', [
    ('Where is the office and how many people are there now?', {}, 'The planner answered.'),
    ('In welchem Raum ist mein Termin? Wie viele Stühle sind frei?', {}, 'Der Planer hat geantwortet.'),
    (QUESTION, {'fresh': False}, 'The planner answered.'),
])
async def test_ineligible_lookup_goes_straight_to_planner(dialogue, question, changes, answer):
    ctx, calls, fast, _ = dialogue([], raw=evidence(**changes),
        planner_outputs=[response({'action': 'answer', 'answer': answer})])
    assert await ctx.process(question) == answer
    assert len(calls) == 1
    fast.assert_not_awaited()


async def test_study_mode_requires_approval_even_for_fast_answers(dialogue, monkeypatch):
    monkeypatch.setenv('ROBOT_OPERATION_MODE', 'study')
    unsupported = response({'action': 'answer', 'answer': '', 'knowledge_outcome': 'no_evidence', 'evidence_ids': []})
    ctx, _, fast, _ = dialogue([], raw=evidence(approved=False), planner_outputs=[unsupported])
    assert '09:00' not in await ctx.process(QUESTION)
    fast.assert_not_awaited()


async def test_planner_rephrasing_does_not_repeat_the_fast_path(dialogue):
    refine = response({'action': 'call_tool', 'tool': 'query_knowledge_base', 'task_id': 'knowledge',
        'args': {'query': 'test office opening time'}})
    ctx, calls, fast, planner = dialogue([response({'answerable': False})], planner_outputs=[refine, PLANNER_ANSWER])
    assert await ctx.process(QUESTION) == 'The planner answered.'
    assert [args['query'] for _, args in calls] == [QUESTION, 'test office opening time']
    assert fast.await_count == 1 and planner.call_count == 2


async def test_empty_model_name_restores_original_route(dialogue, monkeypatch):
    monkeypatch.setattr(agent.config, 'llm_rag_model', '')
    ctx, calls, fast, _ = dialogue([], planner_outputs=[PLANNER_ANSWER])
    assert await ctx.process(QUESTION) == 'The planner answered.'
    assert len(calls) == 1
    fast.assert_not_awaited()


async def test_defer_if_the_whole_payload_cannot_fit(dialogue, monkeypatch):
    monkeypatch.setattr(llm_client.config, 'llm_rag_model_ctx', 256)
    ctx, _, fast, planner = dialogue([], planner_outputs=[PLANNER_ANSWER])
    assert await ctx.process(QUESTION) == 'The planner answered.'
    fast.assert_not_awaited()
    planner.assert_called_once()


async def test_robot_request_goes_to_the_planner_without_a_document_lookup(dialogue):
    ctx, calls, fast, planner = dialogue([], planner_outputs=[response({'action': 'refuse', 'answer': 'Cannot move.'})])
    assert await ctx.process('Turn right, please.') == 'Cannot move.'
    assert not calls
    fast.assert_not_awaited()
    planner.assert_called_once()


async def test_timeout_cancels_fast_transport_and_immediately_allows_planning(dialogue, monkeypatch):
    cancelled = asyncio.Event()

    async def stalled(**_kwargs):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    monkeypatch.setattr(agent.config, 'llm_rag_timeout_s', .02)
    ctx, calls, _, _ = dialogue(stalled, planner_outputs=[PLANNER_ANSWER])
    assert await asyncio.wait_for(ctx.process(QUESTION), 1) == 'The planner answered.'
    assert cancelled.is_set() and len(calls) == 1


async def test_stop_during_fast_answer_suppresses_speech_and_planner(dialogue):
    entered, cancelled = asyncio.Event(), asyncio.Event()

    async def chat(**kwargs):
        if kwargs['model'] == llm_client.config.llm_rag_model:
            return GATE_YES
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    ctx, calls, _, planner = dialogue(chat)
    request = ExecutionContext(QUESTION)
    task = asyncio.create_task(ctx.agent.run(request))
    await asyncio.wait_for(entered.wait(), 1)
    request.cancel_event.set()
    status, answer, _, _ = await asyncio.wait_for(task, 1)
    await asyncio.wait_for(cancelled.wait(), 1)
    assert status == ExecutionStatus.STOPPED and '09:00' not in answer and len(calls) == 1
    planner.assert_not_called()
