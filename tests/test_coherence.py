"""Run with:  python tests/test_coherence.py   (or: python -m pytest tests)"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from coherence.model import Piece, Source, Segment, source_from_dict, DIFF_TYPES, Difference
from coherence.pipeline import analyze, extract_units, observation
from coherence.neutrality import violations

SRC = source_from_dict(json.loads((ROOT / 'data/sources/ridgeline_budget_session.json').read_text(encoding='utf-8')))


def run(body, headline='Budget session'):
    return analyze(Piece('T', headline, body), SRC)


def test_neutrality_catches_judgment_words_and_passes_neutral_ones():
    assert violations('This quote is misleading and the condition was omitted.') == ['misleading', 'omitted']
    assert violations('The source passage includes a condition not present in this quote.') == []
    assert violations('Out of context, deliberately.') == ['Out of context', 'deliberately']


def test_every_observation_template_is_neutral():
    for t in DIFF_TYPES:
        if t == 'none':
            continue
        o = observation(Difference(t, None, 'unit words', 'source words'), SRC)
        assert not violations(o), (t, o)


def test_attribution_extraction_headline_lede_body():
    us = extract_units(Piece('T', 'Okafor: “Volunteer numbers have never been higher.”',
                             '“We are not reducing patrol shifts,” Alvarez said. Later, Brooks said, “We should not wait until something fails.”'))
    got = [(u.position, u.attributed_to) for u in us]
    assert got == [('headline', 'Okafor'), ('lede', 'Alvarez'), ('body', 'Brooks')]


def test_exact_quote_closely_matches_with_full_attribution():
    r = run('Chen said, “The budget is balanced without new borrowing.”')[0]
    assert r['alignment'].status == 'closely_matches' and r['attribution_completeness'] == 4


def test_dropped_condition_is_reported_neutrally_with_questions():
    r = run('Alvarez said, “The county will expand the senior transit program next year.”')[0]
    assert r['alignment'].status == 'differs'
    assert [d.type for d in r['alignment'].differences] == ['dropped_condition']
    assert 'only if the state grant is approved' in r['observations'][0]
    assert r['questions'] and r['questions'][0]['answers'][-1] == 'Not sure'


def test_wrong_speaker_and_no_source():
    r = run('Brooks said, “We are not reducing patrol shifts.”')[0]
    assert 'speaker_mismatch' in [d.type for d in r['alignment'].differences]
    r = run('Chen said, “We are closing two branch libraries this summer.”')[0]
    assert r['alignment'].status == 'no_source_found' and r['attribution_completeness'] == 0


def test_benign_trim_is_not_flagged():
    r = run('Chen said, “The general fund is projected at 84 million dollars.”')[0]
    assert r['alignment'].status == 'closely_matches'


def test_extraction_handles_real_reporting_conventions():
    body = '\n'.join([
        'Save',                                                     # page furniture: skipped
        'Jane Roe, Valley Report',                                  # byline: skipped
        'Photo credit A woman standing by a river',                 # picture caption: skipped
        'Roe described the change as a "slow shift" over years.',   # fragment, credited by name
        '"I saw it coming," she said.',                             # pronoun -> Roe
        '"It started small... then it grew."',                      # continuation, with an ellipsis
        "'The work was worth it'",                                  # quoted subheading
        '"We kept going.',                                          # multi-paragraph quote ...
        '"Nobody gave up," said Roe.',                              # ... closed here, credited after
    ])
    us = extract_units(Piece('X', 'Headline', body))
    got = [(u.text, u.attributed_to, u.kind, u.attribution_cue, u.has_ellipsis, u.paragraphs) for u in us]
    assert got == [
        ('slow shift', 'Roe', 'fragment', 'name', False, 1),
        ('I saw it coming', 'Roe', 'full', 'pronoun', False, 1),
        ('It started small... then it grew.', 'Roe', 'full', 'continuation', True, 1),
        ('The work was worth it', 'Roe', 'subheading', 'section', False, 1),   # credited from its section (Nov 8)
        ('We kept going. Nobody gave up', 'Roe', 'full', 'name', False, 2),
    ], got


class StubNLI:
    """Stand-in for the real model so the wiring can be tested without downloading anything."""
    name = 'stub'

    def __init__(self, verdict):
        self.verdict = verdict

    def compare(self, pairs):
        base = {'entailment': .02, 'neutral': .03, 'contradiction': .02}
        return [{**base, self.verdict: .95} for _ in pairs]


def test_meaning_layer_settles_partly_matches_and_never_touches_settled_ones():
    body = 'Alvarez said, \u201cProperty taxes will increase by 2 percent for most homeowners, unless the reserve fund covers the gap.\u201d'
    plain = analyze(Piece('T', 'Budget', body), SRC)[0]
    assert plain['alignment'].status == 'partly_matches'
    kept = analyze(Piece('T', 'Budget', body), SRC, meaning=StubNLI('entailment'))[0]
    assert kept['alignment'].status == 'closely_matches' and kept['meaning']['entailment'] == .95
    assert [d.type for d in kept['alignment'].differences] == ['reworded']
    flipped = analyze(Piece('T', 'Budget', body), SRC, meaning=StubNLI('contradiction'))[0]
    assert flipped['alignment'].status == 'differs' and 'meaning_differs' in [d.type for d in flipped['alignment'].differences]
    unsure = analyze(Piece('T', 'Budget', body), SRC, meaning=StubNLI('neutral'))[0]
    assert unsure['alignment'].status == 'partly_matches'
    for r in (kept, flipped, unsure):
        assert all(not violations(o) for o in r['observations'])
    # a quote the rules already settled is left alone, whatever the model says
    exact = analyze(Piece('T', 'B', 'Chen said, \u201cThe budget is balanced without new borrowing.\u201d'), SRC, meaning=StubNLI('contradiction'))[0]
    assert exact['alignment'].status == 'closely_matches' and 'meaning' not in exact


def test_related_passage_is_never_upgraded_by_the_model():
    r = analyze(Piece('T', 'B', 'Chen said, \u201cThe county will sell the fairgrounds property next year.\u201d'), SRC, meaning=StubNLI('entailment'))[0]
    assert r['alignment'].status == 'related_passage' and not r['traced']


def test_pronoun_goes_to_the_clause_subject_not_the_last_speech_verb():
    # fictional: Lane is introduced with 'accused' (not a speech verb); 'he said' must not go to Park
    body = ('“We need answers tonight,” Park asked. “The record is plain.”\n'
            'Lane, who rejects the charge, accused his opponent of a “cheap” attack. “I am proud of this county,” he said.\n'
            'Park said little after that.')
    u = {x.text: x for x in extract_units(Piece('P', '', body))}
    assert u['The record is plain.'].attributed_to == 'Park'            # second quote in the same paragraph
    assert u['The record is plain.'].attribution_cue == 'continuation'
    assert u['I am proud of this county'].attributed_to == 'Lane'
    assert u['cheap'].kind == 'fragment' and u['cheap'].attributed_to == 'Lane'   # 'Lane ... accused ... of a' (attribution rule, Nov 8)


def test_single_mark_headline_quote_and_caption_line():
    body = ('In the debate, Park questions Lane. It’s ‘beneath you,’ Democrat responds.\n'
            "'It's quite beneath you': Lane response to Park's attack\n"
            'Lane said he was proud of the county.')
    u = {x.text: x for x in extract_units(Piece('S', '', body))}
    assert u['beneath you'].attributed_to == 'the democrat' and u['beneath you'].attribution_cue == 'role'
    assert u["It's quite beneath you"].kind == 'caption' and u["It's quite beneath you"].attributed_to == 'Lane'


def test_fragment_negation_carried_by_reporter_is_not_flagged_and_unattributed_terms_are_not_traced():
    src = Source('S1', 'transcript', [Segment('Dana Park', 'This is not about the way you pray. It is the way you think.')],
                 'Hall', '2026-01-01', 'Forum')
    kept = analyze(Piece('A', '', 'Park said the issue is not “the way you pray” but “the way you think.”'), src)
    assert [r['alignment'].status for r in kept] == ['closely_matches', 'closely_matches']
    dropped = analyze(Piece('B', '', 'Park said the issue is “the way you pray.”'), src)[0]
    assert dropped['alignment'].status == 'differs'                    # the reporter's sentence lacks the negation
    term = analyze(Piece('C', '', 'Critics called the plan “reckless.”'), src)[0]
    assert term['alignment'].status == 'not_traced' and not term['traced']


def test_role_links_to_a_name_only_when_the_article_states_it_and_only_one_name_fits():
    body = ('Republican Dana Park and Democrat Lee Lane debated in Ohio.\n'
            '“Lane is wrong,” the Republican said.\n'
            'In Iowa, Republican Sam Cole faced Democrat Ann Moy.\n'
            '“Moy is wrong,” the Republican said.\n'
            'Afterward, Republican Dana Park and Republican Sam Cole both spoke to reporters.\n'
            '“Taxes are too high,” the Republican said.')
    u = {x.text: x for x in extract_units(Piece('R', '', body))}
    assert u['Lane is wrong'].attributed_to == 'Dana Park'          # nearest binding in scope
    assert 'Republican Dana Park' in u['Lane is wrong'].attribution_basis
    assert u['Moy is wrong'].attributed_to == 'Sam Cole'           # second section rebinds the role
    assert u['Taxes are too high'].attributed_to == 'the republican'  # two names fit: left as written
    head = extract_units(Piece('H', '', '“Not true,” the Democrat replied.\nDemocrat Lee Lane spoke later.'))[0]
    assert head.attributed_to == 'Lee Lane'                        # later binding, one name in the article
    none = extract_units(Piece('N', '', '“Not true,” the Democrat replied.\nLane spoke later.'))[0]
    assert none.attributed_to == 'the democrat' and not none.attribution_basis   # no stated link: no inference


def test_subheading_split_and_section_credit_organizations_and_nonspeech_attribution():
    body = ("‘Pattern of talk’ vs. ‘Bingo night’\n"
            "“There is that whole pattern of talk again,” Park said.\n"
            "Lane repeatedly said people should be playing “Bingo night” at home.\n"
            "“The convoy left on Monday,” the county's emergency management office (EMO) said.\n"
            "“Only the board can approve it,” Kerr had written.\n"
            "The article repeated false claims by Vale that the plan is a “scam.”\n"
            "'Filming was a relief'\n"
            "“It helped me,” Moy said.\n"
            "“The convoy left early,” a resident said, adding that roads were closed.")
    u = {x.text: x for x in extract_units(Piece('S', '', body))}
    assert u['Pattern of talk'].attributed_to == 'Park' and u['Pattern of talk'].attribution_cue == 'section'
    assert u['Bingo night'].attributed_to == 'Lane'                 # matched to the quote below that uses the same words
    assert u['Filming was a relief'].attributed_to is None          # two speakers in its section (Moy, a resident): no credit
    assert u['Only the board can approve it'].attributed_to == 'Kerr'
    assert u['scam.'].attributed_to == 'Vale' and u['scam.'].kind == 'fragment'
    assert u['The convoy left on Monday'].attributed_to == "county's emergency management office (EMO)"


def test_credit_levels_and_narrow_context_inference():
    body = ("“We will fix the roads,” Dana Park said.\n"
            "Park's claim is that the plan is “fully funded.”\n"
            "Park's framing ignores the costs. Any question about the budget is suddenly labeled “obstruction.”\n"
            "Critics doubt the numbers. The plan is called “reckless.”\n"
            "Park and Lane disagree about it. The dispute is labeled “politics.”\n"
            "Park spoke again later. Residents said the roads were “a mess.”")
    u = {x.text.rstrip('.'): x for x in extract_units(Piece('C', '', body))}
    assert u['We will fix the roads'].credit_level == 'quoted'
    assert u['fully funded'].attributed_to.endswith('Park') and u['fully funded'].credit_level == 'attributed'
    assert u['obstruction'].attributed_to == 'Dana Park' and u['obstruction'].credit_level == 'inferred'
    assert 'preceding sentence' in u['obstruction'].attribution_basis
    assert u['reckless'].attributed_to is None                  # preceding sentence names only a generic group
    assert u['politics'].attributed_to is None                  # two people named before it: no inference
    assert u['a mess'].attributed_to is None                    # its own sentence has a subject, and no labeling verb
    r = analyze(Piece('C', '', body), Source('S', 'transcript', [Segment('Dana Park', 'We will fix the roads.')], 'Hall', '2026-01-01', 'Forum'))
    notes = {x['unit'].text.rstrip('.'): x['credit']['note'] for x in r}
    assert 'inferred' in notes['obstruction'] and not violations(notes['obstruction'])


def test_claim_sorting_groups_sources_and_never_guesses_a_person():
    from coherence.claims import sort_article
    body = '\n'.join([
        'The city council approved the budget on Tuesday.',
        'Spending rose 12% from last year, according to the Office of Budget Review.',
        'A survey of residents suggests most support the plan.',
        'It also suggests a third would pay more for faster repairs.',
        'Road repairs will likely be delayed until spring.',
        'Officials said the delay was due to staff shortages.',
        'The estimated cost is $4 million.',
        'Supplies have reportedly run short.',
        'Mayor Dana Park said the plan was fair.',
        'He also said repairs would start soon.',
        'The council cannot independently verify the survey figures.',
        'Will the plan pass?',
        'Sign up here for our newsletter.',
        'Dana Park grew up in the city and fell ill last winter.'])
    r = {x['text'][:19]: x for x in sort_article(body)}
    assert r['The city council ap']['group'] == 'narration'
    assert r['Spending rose 12% f']['group'] == 'identified' and 'Budget Review' in r['Spending rose 12% f']['credited_to']
    assert r['A survey of residen']['group'] == 'unidentified'
    s = r['It also suggests a ']
    assert s['group'] == 'unidentified' and s['credit_level'] == 'inferred'          # "It" takes the survey by position
    assert r['Road repairs will l']['group'] == 'none' and 'expectation' in r['Road repairs will l']['signals']
    assert r['Officials said the ']['group'] == 'unidentified'                        # a generic group is not findable
    assert r['The estimated cost ']['group'] == 'none' and 'estimate' in r['The estimated cost ']['basis']
    assert r['Supplies have repor']['group'] == 'unidentified'
    assert r['Mayor Dana Park sai']['group'] == 'identified'
    h = r['He also said repair']
    assert h['credit_level'] == 'inferred' and h['credited_to'].endswith('Park')
    assert r['The council cannot ']['group'] == 'note'
    assert r['Will the plan pass?']['group'] == 'question'
    assert r['Sign up here for ou']['group'] == 'clutter'
    assert r['Dana Park grew up i']['group'] == 'narration'                           # idioms are not comparisons
    lone = {x['text'][:10]: x for x in sort_article('Prices are expected to fall.\nShe said the forecast was cautious.')}
    assert lone['She said t']['group'] == 'unidentified'                              # no one to link "she" to: no guess
    assert not any(violations(x['basis']) for x in sort_article(body))


def test_claim_ledger_logs_unchecked_claims_and_records_sightings(tmp=None):
    import tempfile, claim_ledger as cl
    d = Path(tempfile.mkdtemp())
    a1, a2, led = d / 'a1.txt', d / 'a2.txt', d / 'ledger.json'
    a1.write_text('Head\nMayor Dana Park said the plan was fair.\nThe estimated cost is $4 million.\n', encoding='utf-8')
    a2.write_text('Head\nThe estimated cost is $5 million.\nThe estimated cost is $4 million.\n', encoding='utf-8')
    cl.main(['--ledger', str(led), 'add', str(a1), '--outlet', 'One'])
    cl.main(['--ledger', str(led), 'add', str(a1), '--outlet', 'One'])          # adding twice changes nothing
    cl.main(['--ledger', str(led), 'add', str(a2), '--outlet', 'Two'])
    e = json.loads(led.read_text(encoding='utf-8'))['claims']
    assert len(e) == 1 and e[0]['group'] == 'none'                            # the named-source sentence is not logged
    assert len(e[0]['sightings']) == 3 and len(cl.origins(e[0])) == 2         # identical wording in two outlets: one origin
    assert any('figures_differ' in s for s in e[0]['sightings'])
    cl.main(['--ledger', str(led), 'source', 'L0001', '--source', 'council minutes', '--wording', 'matches'])
    cl.main(['--ledger', str(led), 'note', 'L0001', 'first reading'])
    e = json.loads(led.read_text(encoding='utf-8'))['claims'][0]
    assert e['status'] == 'source found' and e['reader_notes'][0]['note'] == 'first reading'
    assert 'true' not in json.dumps(e).lower() and 'false' not in json.dumps(e).lower()


def test_pronoun_takes_a_source_named_as_subject_and_chains_end_at_a_name():
    from coherence.claims import sort_article
    def by(body):
        return {x['text'][:14]: x for x in sort_article(body)}
    r = by('A survey of residents suggests most back the plan.\nThe survey also asked about parking.\n'
           'It suggests most want more spaces.\nWhen asked about fees, the survey suggests half oppose them.')
    assert r['It suggests mo']['credited_to'] == 'A survey of residents' and r['It suggests mo']['credit_level'] == 'inferred'
    assert r['When asked abo']['credited_to'] == 'A survey of residents'
    r = by('A survey of residents suggests most back the plan.\nThe storm closed roads for two days.\nIt suggests repairs will take weeks.')
    assert r['It suggests re']['group'] == 'unidentified' and r['It suggests re']['credited_to'] == 'It'   # sentence before is not a source
    assert 'names no source' in r['It suggests re']['basis']
    r = by('It suggests prices will rise.\nThe data suggests wages will fall.')
    assert r['The data sugge']['credited_to'] == 'The data'                    # never inherits a bare "It"
    assert not any(violations(x['basis']) for x in r.values())


def test_continuation_marker_notes_a_possible_link_without_crediting():
    from coherence.claims import sort_article
    r = {x['text'][:12]: x for x in sort_article(
        'Sales reached 400 units, according to the Trade Board.\nBy comparison, sales in 2025 were 520 units.\n'
        'That means sales fell 23%.\nIn addition, prices rose this year.')}
    c = r['By compariso']
    assert c['group'] == 'none' and c['credited_to'] == ''                     # never credited
    assert c['continuation'] == 'no source in this sentence; it may continue what the sentence before credits to the Trade Board ("By comparison")'
    assert r['That means s']['continuation'] == ''                             # no marker: no note
    assert r['In addition,']['continuation'] == ''                             # sentence before credits no one
    assert not violations(c['continuation'])


def test_forward_note_needs_a_tie_word_and_never_credits():
    from coherence.claims import sort_article
    r = {x['text'][:12]: x for x in sort_article(
        'In spring, sales rose by 30 units.\nIn autumn, however, sales fell 12%, Trade Board figures show.\n'
        'Prices are higher this year.\nThe Trade Board put the average price at 40 dollars.')}
    a = r['In spring, s']
    assert a['group'] == 'none' and a['credited_to'] == ''
    assert a['forward'] == 'no source in this sentence; the next sentence, tied to it by "however", credits Trade Board figures'
    assert r['Prices are h']['forward'] == ''                                  # next sentence credits a source but has no tie word
    assert not violations(a['forward'])


def test_trace_records_the_search_not_the_claim_and_keeps_the_one_step_limit():
    import tempfile, claim_ledger as cl
    d = Path(tempfile.mkdtemp())
    a, led = d / 'a.txt', d / 'ledger.json'
    a.write_text('Head\nThe strikes peaked with 370 drones.\n', encoding='utf-8')
    cl.main(['--ledger', str(led), 'add', str(a), '--outlet', 'One'])
    cl.main(['--ledger', str(led), 'trace', 'L0001', '--looked', 'related article', '--found', 'no'])
    e = json.loads(led.read_text(encoding='utf-8'))['claims'][0]
    assert e['status'] == 'not traced' and e['group'] == 'none'               # the article's group never changes
    cl.main(['--ledger', str(led), 'trace', 'L0001', '--looked', 'agency site', '--found', 'no'])
    e = json.loads(led.read_text(encoding='utf-8'))['claims'][0]
    assert [t['step'] for t in e['trace_steps']] == [1, 2] and cl.TRACE_LIMIT == 1
    cl.main(['--ledger', str(led), 'source', 'L0001', '--source', 'agency bulletin', '--wording', 'matches'])
    assert json.loads(led.read_text(encoding='utf-8'))['claims'][0]['status'] == 'source found'   # a later look can still find it


def test_link_is_the_authors_citation_for_its_sentence_and_the_unsourced_ones_after_it_in_its_paragraph():
    from coherence.claims import sort_article
    body = ('At least [50 people were killed](https://example.org/toll) in the strike. Roads stayed closed for two days.\n'
            'Officials said 3 more died. Power was cut to 400 homes.\n'
            'Prices rose 5% in [the region](https://example.org/prices). Mayor Dana Park said wages rose 2%. Rents climbed 4%.')
    r = {x['text'][:10]: x for x in sort_article(body)}
    a = r['At least 5']
    assert a['text'] == 'At least 50 people were killed in the strike.'                  # link syntax removed from the text
    assert a['group'] == 'identified' and a['credit_level'] == 'linked'
    assert a['linked'] == 'the author cites https://example.org/toll by link ("50 people were killed")'
    b = r['Roads stay']
    assert b['group'] == 'identified' and b['credit_level'] == 'linked (inferred)'       # same paragraph, no source of its own
    assert r['Power was ']['credit_level'] != 'linked (inferred)'                        # "Officials said" in between ended the run
    assert r['Rents clim']['credit_level'] == ''                                        # a named source in between ends the run
    assert not any(violations(x['linked']) for x in r.values())


def test_intent_claims_without_a_source_are_shown_as_such():
    from coherence.claims import sort_article
    r = {x['text'][:12]: x for x in sort_article(
        'The strikes were designed to cut fuel exports.\nThe board said the cuts were meant to save money.\nThe bridge opened in May.')}
    a = r['The strikes ']
    assert a['group'] == 'none' and 'intent' in a['signals']
    assert a['intent'] == 'states a purpose ("designed to"), with no source for it'
    b = r['The board sa']
    assert b['group'] == 'unidentified' and b['intent'] == ''                # the purpose is credited (here to "The board")
    assert r['The bridge o']['intent'] == '' and not violations(a['intent'])


def test_second_outlet_fixes_groups_present_tense_and_glued_titles():
    from coherence.claims import sort_article
    from coherence.extract import extract_units
    body = ('Turnout rose 5%, according to Dana Park, a pollster.\n'
            '"Every party has to earn votes," he said.\n'
            'While half of Democrats said they would vote, a third of Independents said the same.\n'
            '"We should not over read it," he added.\n'
            'Democrats argue the slate drove enthusiasm. Several states away, a rival took a different approach.\n'
            'Much of that was reflected in exit polling. Early analysis from CIRCLE indicates that 15% switched.\n'
            'Some gains may have come from voters who stayed home. How the results broke down by age')
    r = {x['text'][:14]: x for x in sort_article(body)}
    assert r['While half of ']['group'] == 'unidentified'                      # "Independents" is a group, not a person
    assert r['Democrats argu']['group'] == 'unidentified'
    assert r['Several states']['group'] != 'unidentified'                      # "states" here is a noun
    assert r['Much of that w']['credited_to'] == 'exit polling'
    assert r['Early analysis']['group'] == 'identified'
    assert r['Some gains may']['group'] == 'none'                               # found despite the title glued after it
    assert r['How the result']['group'] == 'clutter'
    u = {x.text[:10]: x for x in extract_units(Piece('N', '', body))}
    assert u['We should '].attributed_to != 'Independents'                     # never a wrong person


def test_link_date_is_shown_and_an_earlier_link_is_marked():
    from coherence.claims import sort_article, link_date
    assert link_date('https://www.npr.org/2026/10/16/nx-s1/gen-z') == '2026-10-16'
    assert link_date('https://www.aljazeera.com/news/2026/11/6/toll') == '2026-11-06'
    assert link_date('https://www.brookings.edu/articles/younger-voters/') == ''
    r = sort_article('Turnout rose 5% in [the city](https://example.org/2026/10/16/turnout).', '2026-11-08')[0]
    assert r['linked'].endswith('; linked article dated 2026-10-16, before this article (2026-11-08)')
    r = sort_article('Turnout rose 5% in [the city](https://example.org/turnout).', '2026-11-08')[0]
    assert 'dated' not in r['linked']                                           # no date in the address: nothing claimed


def test_link_run_crosses_paragraphs_but_ends_at_a_subheading():
    from coherence.claims import sort_article
    body = ('Turnout rose 5% in [the city](https://example.org/turnout).\n'
            '[Elections](https://example.org/elections)\n'
            'Young voters made up 11% of the total.\n'
            'Sponsor Message\n'
            'Rural turnout fell 3%.\n'
            'What the results mean\n'
            'Prices rose 4% this year.')
    r = {x['text'][:10]: x for x in sort_article(body)}
    assert r['Young vote']['credit_level'] == 'linked (inferred)'              # a related-link line does not end the section
    assert r['Rural turn']['credit_level'] == 'linked (inferred)'              # nor does a sponsor line
    assert r['Prices ros']['credit_level'] == ''                                # a subheading does


def test_respondents_figures_continue_the_named_account_before_them():
    from coherence.claims import sort_article
    r = {x['text'][:10]: x for x in sort_article(
        'Dana Park, who runs the City Poll, notes that turnout interest was high.\nWhile half of renters said they would vote, few owners did.\n'
        'Exit polling showed a shift.\nMore than eight in 10 said prices rose.')}
    a = r['While half']
    assert a['group'] == 'identified' and a['credited_to'] == 'Dana Park' and a['credit_level'] == 'inferred'
    assert r['More than ']['credited_to'] != 'Dana Park'                       # after an unnamed source: not linked


def test_he_said_after_according_to_takes_the_credited_person():
    body = ('Turnout surprised both parties, according to Dana Park, a pollster.\n'
            '"Every party has to earn votes," he said.')
    u = extract_units(Piece('N', '', body))[0]
    assert u.attributed_to == 'Dana Park'
    body = 'Turnout surprised both parties, critics said.\n"Every party has to earn votes," he said.'
    assert extract_units(Piece('N', '', body))[0].attributed_to is None       # no one named: still left blank


def test_speaker_separated_by_a_clause_and_a_document_with_a_named_author():
    body = ('Mayor Dana Park, whose office ran the audit, said on a call last week, "The counts were clean."\n'
            'Lee Brandt, counsel with the County Board (CB), wrote, "We found no errors."\n'
            'The final review of the plan by Deputy Director Sam Ortiz states, "The plan meets every standard."\n'            'The review of "Plan 2.1," by Inspector Ana Ruiz states, "Version 2.1 fails two checks."\n'            'The order by Director of Elections Kim Vo states, "The count stands."\n'
            'The plan, which critics opposed, was adopted, "a quiet win."')
    u = {x.text[:10]: x for x in extract_units(Piece('N', '', body))}
    assert u['The counts'].attributed_to.endswith('Dana Park')
    assert u['We found n'].attributed_to == 'Lee Brandt'
    d = u['The plan m']
    assert d.attributed_to.endswith('Sam Ortiz') and d.credit_level == 'attributed'     # the document's author, credited
    assert u['a quiet wi'].attributed_to is None                                       # no speech verb: no credit
    assert u['Version 2.'].attributed_to.endswith('Ana Ruiz')                          # a version number does not end the sentence
    assert u['The count '].attributed_to == 'Kim Vo'                                   # a title with "of" before the name stays out of it


def test_held_out_fixes_actions_self_descriptions_relative_credits_nouns_and_linked_narration():
    from coherence.claims import sort_article
    body = ('On Thursday Acme announced the purchase of Zenith for $5 million. Acme announced that the deal closed.\n'
            'Dana Park founded Orbit, which describes itself as the largest maker of kiosks.\n'
            'Zenith spent years fending off claims from rivals, who alleged that its scanners failed.\n'
            'The fallout from those claims led to lawsuits. Most concerns sat in the evaluation reports.\n'
            'The county audit found the alleged errors were small. The company alleged that rivals lied.\n'
            'Ballots were [counted by hand](https://example.org/count) on Monday. The tally was then sealed.')
    r = {x['text'][:14]: x for x in sort_article(body)}
    assert r['On Thursday Ac']['group'] == 'none' and r['On Thursday Ac']['credited_to'] == ''   # an announced event, not a credit
    assert r['Acme announced']['group'] == 'identified'                         # "announced that ..." passes on a claim
    o = r['Dana Park foun']
    assert o['group'] == 'none' and 'self-description by Orbit' in o['basis']
    z = r['Zenith spent y']
    assert z['group'] == 'none' and 'credited to rivals' in z['basis']
    assert r['The fallout fr']['credited_to'] == ''                             # "claims" here is a noun
    assert r['Most concerns ']['credited_to'] == ''                             # and so is "reports"
    assert r['The company al']['verb'] == 'alleged'                             # "alleged" as a verb is a credit, not "allegedly"
    assert r['Ballots were c']['credit_level'] == 'linked'                      # a linked sentence counts even without a signal
    assert r['The tally was ']['credit_level'] == 'linked (inferred)'
    assert not any(violations(x['basis']) for x in r.values())


def test_link_markup_inside_a_quote_is_not_part_of_the_words():
    body = 'Park made claims of "[rampant](https://example.org/x)" fraud, critics said.\n"We counted [every ballot](https://example.org/y) twice," Park said.'
    u = [x.text for x in extract_units(Piece('N', '', body))]
    assert 'rampant' in u and any(x.startswith('We counted every ballot twice') for x in u)



# ---------- reader checklist (Nov 10 2026): qualitative marks, evidence, no numbers shown to readers
from coherence import checklist
from coherence.claims import sort_article

DEMO = ('“We are cutting library hours this year,” Alvarez said at Thursday’s session. '
        'Alvarez said, “The county will expand the senior transit program next year.” '
        'Chen said, “The general fund is projected at 84 million dollars.” '
        'Brooks said, “Response times in the north district averaged 9 minutes last year.” '
        'Chen said, “The county will sell the fairgrounds property next year.”')


def _marks(panel):
    return {it['id']: it['mark'] for it in panel['items']}


def test_checklist_marks_follow_the_observations_and_keep_factual_and_context_apart():
    res = run(DEMO)
    m = _marks(checklist.evaluate(res, sort_article(DEMO)))
    assert m['A1'] == 'met'                      # every quote names a speaker
    assert m['A3'] == 'partly_met'               # the fairgrounds quote has only a related passage
    assert m['A4'] == 'partly_met'               # Okafor's words credited to Chen
    assert m['B1'] == 'partly_met'               # the dropped "not" (factual)
    assert m['C1'] == 'partly_met'               # the dropped condition (contextual), not counted under B1
    assert m['B2'] == 'met' and m['D1'] == 'cant_check'
    b1 = next(it for it in checklist.evaluate(res, sort_article(DEMO))['items'] if it['id'] == 'B1')
    assert [e['text'] for e in b1['evidence']] == ['We are cutting library hours this year']


def test_checklist_without_a_source_and_items_not_yet_observed():
    body = 'Chen said, “The budget is balanced.”\n\nOfficials said costs rose 5% last year.'
    p = checklist.evaluate(None, sort_article(body), units=extract_units(Piece('T', '', body)))
    m = _marks(p)
    assert m['A3'] == m['A4'] == m['B1'] == m['C1'] == 'cant_check'
    assert m['A1'] == 'partly_met'               # "officials said" names no findable source
    for it in p['items']:
        if it['id'] in ('A2', 'B3', 'C2', 'C3', 'C4', 'E3', 'E5', 'E6'):
            assert it['mark'] == 'cant_check' and it['why'] == checklist.NOT_YET
        if it['id'] in ('D2', 'E1', 'E2', 'E4'):                       # pasted text: these need the saved page
            assert it['mark'] == 'cant_check' and it['why'] == checklist.NEEDS_PAGE
    assert len(p['items']) == 20 and len(p['always_cant_check']) == 3


def test_checklist_links_and_dates():
    body = ('Costs rose 5% last year, according to the [county audit](https://example.gov/2026/03/01/audit). '
            'Officials said fees rose 3%. Turnout rose 4%, the [state office](https://example.gov/turnout) reported.')
    rows = sort_article(body, '2026-11-08')
    p = checklist.evaluate(None, rows, published='2026-11-08', units=[])
    m = _marks(p)
    assert m['A5'] == 'partly_met'
    d1 = next(it for it in p['items'] if it['id'] == 'D1')
    assert d1['mark'] == 'partly_met' and 'example.gov/turnout' in d1['evidence'][0]['notes'][0]
    assert _marks(checklist.evaluate(None, rows, published='', units=[]))['D1'] == 'cant_check'


def test_checklist_text_is_neutral_and_shows_no_percentages():
    res = run(DEMO)
    p = checklist.evaluate(res, sort_article(DEMO))
    text = checklist.render(p, show_how_matched=True)
    assert '%' not in text and not violations(text)
    for it in checklist.load_spec()['items']:
        for t in it['marks'].values():
            assert not violations(t), (it['id'], t)
    # the count behind an outcome is a count, on request only, and never a percentage in observations
    assert 'words found in the source, in order' in text
    assert '%' not in ' '.join(o for r in res for o in r['observations'])
    assert 'How this was matched' not in checklist.render(p)

def test_pronouns_never_cross_the_article_own_she_or_he_and_opening_words_are_not_people():
    from coherence.claims import sort_article
    from coherence.extract import extract_units, Piece
    # synthetic: the article calls Park "she"; a later "He said" must not be credited to her
    body = ('Dana Park said the plan was fair.\n\n'
            'She also asked Lee Brandt in March about the vote. He said no at the time, adding he had not heard of it.')
    r = {x['text'][:8]: x for x in sort_article(body)}
    assert r['He said ']['credited_to'] != 'Dana Park'
    assert r['He said ']['group'] == 'unidentified'
    # same pronoun still resolves
    r = {x['text'][:8]: x for x in sort_article('Dana Park said the plan was fair.\n\nShe also said turnout rose 5%.')}
    assert r['She also']['credited_to'] == 'Dana Park'
    # quote layer: an opening word is never the speaker; the article's "she" is Park
    body = ('Officials are trying new steps, Dana Park said. Those actions include new rules and new demands. '
            'All of this amounts to an "unprecedented moment," she said.')
    u = extract_units(Piece('N', '', body))[0]
    assert u.attributed_to == 'Dana Park'
    body = ('Dana Park said the plan was fair. She praised it. '
            '"It will not hold," he said.')
    assert extract_units(Piece('N', '', body))[0].attributed_to is None


def test_related_story_list_items_are_page_furniture_not_quotes():
    body = ('Kyiv said the strikes continued, Ukraine\u2019s military said.\n'
            'list 3 of 4Claims of a Ukrainian \u2018secret prison\u2019 went viral. What really happened?\n'
            'end of list\n'
            '\u201cThe attacks will go on,\u201d Petrenko said.')
    us = extract_units(Piece('R', '', body))
    assert [u.text for u in us] == ['The attacks will go on']
    assert us[0].attributed_to == 'Petrenko'


# ---------- saved pages (Nov 10 2026): built on a synthetic page, never on the held-out articles
from coherence.page import read_html

PAGE = """<html><head><title>Council vote | Example News</title>
<link rel="canonical" href="https://news.example.org/2026/03/15/council-vote">
<meta property="og:title" content="Council vote">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"NewsArticle",
 "headline":"Council approves transit plan after long debate","datePublished":"2026-03-15T10:00:00Z",
 "author":[{"@type":"Person","name":"Dana Ruiz | druiz@example.org"}]}</script></head>
<body><nav><p>Home News Sport Weather and a long menu line that should never be read as article text at all</p></nav>
<header><h1>Council approves transit plan after long debate</h1>
<p class="subhead">The plan passed 5-2, with a condition that state money arrives first, officials said.</p></header>
<main><div class="article-body">
<p>The county council approved the transit plan on Thursday, according to the <a href="/2026/03/14/minutes">meeting minutes</a>.</p>
<figure><img src="x.jpg"><figcaption>Commissioner Ray Brooks speaks during the session. (Photo: Example)</figcaption></figure>
<section class="more-on"><h2>Recommended Stories</h2><ul><li><span class="screen-reader-text">list 1 of 2</span>
<a href="/other">Claims of a 'secret deal' went viral</a></li></ul></section>
<h2>What comes next</h2>
<p>“We will expand service next year, but only if the state grant is approved,” Alvarez said after the vote.</p>
<p>Correction: An earlier version of this story gave the wrong date for the vote.</p>
</div></main><footer><p>Copyright Example News, all rights reserved, and a long footer paragraph to ignore.</p></footer></body></html>"""


def test_saved_page_reads_body_links_byline_dates_and_leaves_furniture_out():
    p = read_html(PAGE)
    assert p['headline'] == 'Council approves transit plan after long debate'
    assert p['url'] == 'https://news.example.org/2026/03/15/council-vote'
    assert p['published'].startswith('2026-03-15') and p['authors'] == ['Dana Ruiz'] and p['type'] == 'NewsArticle'
    lines = p['body'].splitlines()
    assert lines[0].startswith('The plan passed 5-2')                     # the standfirst, the author's own text
    assert '[meeting minutes](https://news.example.org/2026/03/14/minutes)' in lines[1]   # relative link completed
    assert 'What comes next' in lines
    body = p['body']
    for gone in ('menu line', 'Recommended', 'list 1 of 2', 'secret deal', 'Copyright'):
        assert gone not in body, gone
    # captions are read as marked lines (decided Nov 10 2026)
    assert p['captions'] == ['Commissioner Ray Brooks speaks during the session. (Photo: Example)']
    assert p['captions'][0] in lines
    assert p['corrections'] == ['Correction: An earlier version of this story gave the wrong date for the vote.']
    us = extract_units(Piece('P', p['headline'], body))
    assert [(u.text[:20], u.attributed_to) for u in us] == [('We will expand servi', 'Alvarez')]


def test_checklist_reads_page_items_and_asks_for_a_saved_page_when_pasted():
    p = read_html(PAGE)
    piece = Piece('P', p['headline'], p['body'])
    m = _marks(checklist.evaluate(None, sort_article(p['body']), units=extract_units(piece), page=p))
    assert m['E1'] == m['E2'] == m['E4'] == m['D2'] == 'met' and m['D1'] == 'met'
    pasted = checklist.evaluate(None, sort_article(p['body']), units=[])
    e1 = next(it for it in pasted['items'] if it['id'] == 'E1')
    assert e1['mark'] == 'cant_check' and e1['why'] == checklist.NEEDS_PAGE
    upd = dict(p, corrections=['This story has been updated with additional details.'])
    assert _marks(checklist.evaluate(None, [], units=[], page=upd))['D2'] == 'partly_met'
    assert _marks(checklist.evaluate(None, [], units=[], page=dict(p, corrections=[])))['D2'] == 'not_met'


def test_saved_page_paywall_class_is_not_furniture_and_bios_are_not_a_standfirst():
    page = """<html><head><script type="application/ld+json">{"@type":"Article","headline":"Board rejects system",
    "author":{"name":"Sam Ortiz"}}</script></head><body>
    <div class="post-top"><h1>Board rejects system</h1>
    <div class="writer-box"><p>Sam Ortiz is a senior reporter who covers state politics and energy policy for the paper.</p></div></div>
    <div class="asset-body has-fixed-share"><div id="article-body" class="asset-content subscriber-premium">
    <p>The state board rejected the voting system in January, citing its own examiners' reports in full.</p>
    <p>“The system did not meet the standard,” the board's lawyer, Lee Park, said in a statement.</p>
    </div></div></body></html>"""
    p = read_html(page)
    lines = p['body'].splitlines()
    assert lines[0].startswith('The state board rejected') and len(lines) == 2
    assert 'senior reporter' not in p['body']


def test_a5_groups_unlinked_claims_by_source_and_tool_words_stay_neutral():
    body = ('Gains fell to 117 sq km, according to the Institute for the Study of War (ISW).\n\n'
            'In October, however, Russia lost territory, ISW assessments show.\n\n'
            'Novak said three refineries were hit.\n\n'
            'The Kremlin dismissed the report as fake news.')
    p = checklist.evaluate(None, sort_article(body), units=[])
    a5 = next(it for it in p['items'] if it['id'] == 'A5')
    heads = [e['text'] for e in a5['evidence']]
    assert any('Institute for the Study of War (ISW)' in h for h in heads)
    isw = next(e for e in a5['evidence'] if 'ISW' in e['text'])
    assert len(isw['items']) == 2                         # both namings of ISW under one heading
    assert not any(ch.isdigit() for h in heads for ch in h.replace('117', ''))   # no counts in the headings
    text = checklist.render(p)
    assert 'fake news' in text                            # the article's words are shown as written
    assert not violations(checklist.tool_text(p))         # the tool's own words pass the neutrality check


def test_mixed_credit_gives_the_identifiable_source_primary_credit():
    r = sort_article('Gains fell sharply this year, according to the latest figures from independent observers and '
                     'Kyiv’s military.')[0]
    assert r['group'] == 'identified' and r['credited_to'] == 'Kyiv’s military'
    assert 'the latest figures from independent observers' in r['basis'] and 'not named' in r['basis']
    r = sort_article('Zelenskyy and his prime minister have cited these trends as the reasons for the strikes.')[0]
    assert r['group'] == 'identified' and r['basis'] == ''      # a role tied to a named person is not unnamed


def test_headline_quote_takes_a_role_the_article_links_to_one_name():
    p = Piece('H', 'Debate turns sharp. It’s ‘beneath you,’ Democrat responds.',
              'Republican Sam Cole questioned his Democratic opponent Ana Ruiz’s record.\n'
              '“That is beneath you,” Ruiz said.')
    u = extract_units(p)[0]
    assert u.text == 'beneath you' and u.attributed_to == 'Ana Ruiz' and u.attribution_cue == 'role'
    p2 = Piece('H', 'It’s ‘beneath you,’ Democrat responds.',
               'Democrat Ana Ruiz and Democrat Lee Park spoke.')         # two names for the role: left as written
    assert extract_units(p2)[0].attributed_to is None


def test_topic_aside_is_not_the_speaker_and_a_relative_clause_pronoun_takes_its_sentence_subject():
    body = ('“Nobody should practice it,” Rogers said.\n'
            'And The Muslim Brotherhood, he said, is “not accepted in the community.”')
    us = extract_units(Piece('T', '', body))
    assert [(u.text[:12], u.attributed_to) for u in us] == [('Nobody shoul', 'Rogers'), ('not accepted', 'Rogers')]
    body = ('“We are winning,” Rogers said.\n\n'
            'Rogers made a point of talking about voters who he said were supporting him instead.')
    r = next(x for x in sort_article(body) if x['text'].startswith('Rogers made'))
    assert r['group'] == 'identified' and r['credited_to'] == 'Rogers' and 'subject of this sentence' in r['basis']


def test_parenthetical_he_said_and_embedded_who_he_said():
    body = ('Rogers insisted after the debate that he opposed it.\n'
            '“Nobody should practice it,” he said.\n'
            'And The Muslim Brotherhood, he said, is “not accepted in the community.”')
    us = extract_units(Piece('M', '', body))
    assert [u.attributed_to for u in us] == ['Rogers', 'Rogers']   # never "The Muslim Brotherhood"
    r = sort_article('Rogers spoke to reporters after the debate.\n\n'
                     'Rogers talked about voters who might have backed Democrats who he said were supporting him now.')[-1]
    assert 'supported' not in r['credited_to'] and 'backed' not in r['credited_to']
    assert r['credited_to'] in ('Rogers', 'he')

if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn(); print('ok', name)
