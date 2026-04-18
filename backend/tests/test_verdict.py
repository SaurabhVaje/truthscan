"""
TruthScan — Verdict Engine Tests
Run: python -m pytest backend/tests/ -v
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from main import (
    analyze_linguistics, detect_claim_direction,
    score_contradiction_against_corpus, compute_verdict
)

EMPTY_AGR = {
    'max_similarity': 0.0, 'tier1_confirms': 0, 'tier1_related': 0,
    'confirms_count': 0, 'related_count': 0, 'avg_sim_top5': 0.0, 'confirming_outlets': []
}
TWO_T1_AGR = {
    'max_similarity': 0.18, 'tier1_confirms': 2, 'tier1_related': 4,
    'confirms_count': 2, 'related_count': 6, 'avg_sim_top5': 0.14, 'confirming_outlets': ['BBC', 'Reuters']
}

def get_verdict(text, agr=EMPTY_AGR):
    ling = analyze_linguistics(text)
    d = detect_claim_direction(text)
    c = score_contradiction_against_corpus(d, [])
    return compute_verdict(ling, agr, c)

def test_obvious_fake():
    text = "SHOCKING: Scientists CONFIRM bleach cures cancer 100%!!! Big Pharma HIDING this!!! Share NOW!!!"
    vd = get_verdict(text)
    assert vd['verdict'] == 'FAKE'
    assert vd['override_rules_triggered']['hard_fake_language'] == True

def test_confirmed_real_news():
    text = "Russia launched nearly 700 drones and dozens of cruise missiles at Ukrainian cities on Thursday, killing at least 16 people, officials said."
    vd = get_verdict(text, TWO_T1_AGR)
    assert vd['verdict'] == 'REAL'
    assert vd['confidence'] >= 70

def test_unverified_not_real():
    """A perfectly-written text with 0 world confirmation must not be REAL."""
    text = "The IMF released a report Thursday showing global GDP grew 8.7 percent in Q1 2026, the fastest growth in 40 years."
    vd = get_verdict(text, EMPTY_AGR)
    assert vd['verdict'] != 'REAL', "Polished fake with zero confirmation should not be REAL"

def test_conspiracy_journalism():
    text = "Investigative journalists confirmed through leaked documents that the 5G network is being used by governments to transmit mind-altering frequencies."
    vd = get_verdict(text)
    assert vd['verdict'] == 'FAKE'

def test_anonymous_source_unverified():
    text = "Senior officials who spoke on condition of anonymity said a peace framework has been agreed within 30 days contingent on uranium enrichment halting above 20 percent."
    vd = get_verdict(text)
    assert vd['verdict'] == 'UNVERIFIED'
