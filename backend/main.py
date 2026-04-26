"""

New pipeline additions:
  - Directional claim extraction (what the text claims happened)
  - Contradiction pair dictionary (open↔close, rise↔fall, allow↔ban, etc.)
  - Cross-check: do found articles say the OPPOSITE of the claim?
  - Hard sensationalism override: score ≥8 with no citations → cannot be REAL
  - Absolutist language detector ("permanently", "forever", "100%", "never")
  - Claim polarity mismatch scoring
"""

import re, math, random, asyncio, hashlib, urllib.parse
from collections import Counter
from datetime import datetime, timedelta

import feedparser, httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, validator

app = FastAPI(title="TruthScan v5.0", version="5.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control":   "no-cache",
}

# ── Google News RSS — 8 editions ──────────────────────────
GNEWS_EDITIONS = [
    ("US",        "en-US", "US"),
    ("UK",        "en-GB", "GB"),
    ("India",     "en-IN", "IN"),
    ("Australia", "en-AU", "AU"),
    ("Canada",    "en-CA", "CA"),
    ("Singapore", "en-SG", "SG"),
    ("Ireland",   "en-IE", "IE"),
    ("S. Africa", "en-ZA", "ZA"),
]

# ── Static RSS baseline (15 international feeds) ──────────
STATIC_FEEDS = [
    ("BBC News",         "https://feeds.bbci.co.uk/news/rss.xml"),
    ("BBC World",        "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("NPR",              "https://feeds.npr.org/1001/rss.xml"),
    ("The Guardian",     "https://www.theguardian.com/world/rss"),
    ("Al Jazeera",       "https://www.aljazeera.com/xml/rss/all.xml"),
    ("Reuters (hub)",    "https://rsshub.app/reuters/world"),
    ("AP News (hub)",    "https://rsshub.app/apnews/topics/apf-topnews"),
    ("DW News",          "https://rss.dw.com/rdf/rss-en-world"),
    ("France24",         "https://www.france24.com/en/rss"),
    ("Times of India",   "https://timesofindia.indiatimes.com/rssfeedstopstories.cms"),
    ("The Hindu",        "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("South China Post", "https://www.scmp.com/rss/91/feed"),
    ("Sydney Morn. Her", "https://www.smh.com.au/rss/world.xml"),
    ("CBC Canada",       "https://www.cbc.ca/cmlink/rss-world"),
    ("Irish Times",      "https://www.irishtimes.com/cmlink/news-1.1319946"),
]

# ── Outlet credibility tiers ───────────────────────────────
TIER1 = {
    "reuters","associated press","ap news","bbc","guardian","npr",
    "new york times","washington post","economist","financial times",
    "wall street journal","bloomberg","dw news","france24","al jazeera",
    "cbc","abc news","cbs news","nbc news","pbs","times of india",
    "the hindu","south china morning post","sydney morning herald",
    "irish times","afp","sky news","euronews",
}
TIER2 = {
    "cnn","fox news","msnbc","independent","telegraph","politico",
    "axios","the hill","business insider","vox","time","newsweek",
    "daily mail","huffpost","vice","buzzfeed news",
}

# ══════════════════════════════════════════════════════════
# CLAIM CONTRADICTION ENGINE  ← KEY FIX
# ══════════════════════════════════════════════════════════

# Pairs of words that mean opposite things about the same subject.
# If the input says A and found articles say B (or vice versa) → contradiction.
CONTRADICTION_PAIRS = [
    # Economy / markets
    ({"rise","rises","rose","surge","surged","soar","gains","up","rally","boom","jumped"},
     {"fall","falls","fell","crash","crashed","drop","drops","dropped","collapse","freefall","down","plunge","tank"}),
    # Access / openness
    ({"open","opens","opened","reopen","reopened","allow","allows","allowed","clear","cleared","free"},
     {"close","closes","closed","shut","shuts","shutdown","block","blocks","blocked","ban","banned","restrict","restricted","seize","seized"}),
    # Confirmation
    ({"confirm","confirms","confirmed","prove","proves","proven","verify","verified","true","real"},
     {"deny","denies","denied","debunk","debunked","false","fake","disprove","refute","reject","rejected"}),
    # Agreement / peace
    ({"agree","agreed","ceasefire","peace","deal","treaty","negotiate","talks","truce"},
     {"reject","rejected","refuse","refused","war","attack","strike","bomb","invade","escalate"}),
    # Health
    ({"cure","cures","cured","treat","treats","effective","works","heals","prevent"},
     {"fail","fails","ineffective","worsen","dangerous","harmful","deadly","no cure","kills"}),
    # Alive / dead
    ({"alive","survive","survived","lives","living","healthy","safe"},
     {"dead","dies","died","killed","death","fatal","deceased"}),
    # Increase / decrease
    ({"increase","increases","increased","grow","grows","grew","higher","more","double","triple"},
     {"decrease","decreases","decreased","reduce","reduces","reduced","lower","less","cut","half"}),
    # Win / loss
    ({"win","wins","won","victory","beat","beats","defeated"},
     {"lose","loses","lost","defeat","lost","fail","failed"}),
    # Legal
    ({"legal","legalise","legalised","approved","authorised","permit","allowed"},
     {"illegal","ban","banned","outlawed","criminalised","forbidden","prohibited"}),
]

ABSOLUTIST_WORDS = {
    # Only multi-word phrases that NEVER appear in real journalism
    "permanently destroyed", "forever gone", "100% proven", "100% confirmed",
    "guaranteed cure", "proven fact", "confirmed forever", "destroy forever",
    "immediately collapsed", "overnight collapse", "collapsed overnight",
    "end of the world", "end of civilization", "world is over",
    "never existed", "never happened",
}
# Single absolutist words — only flag when combined with sensationalism
ABSOLUTIST_SINGLE = {"permanently", "forever", "never again", "100%", "guaranteed"}

def detect_claim_direction(text: str) -> dict:
    """
    Detect which side of contradiction pairs the input text sits on.
    Returns a map of detected positive/negative directions.
    """
    lower = text.lower()
    detected = {"positive_poles": [], "negative_poles": []}
    for pos_set, neg_set in CONTRADICTION_PAIRS:
        pos_hit = [w for w in pos_set if re.search(r'\b' + w + r'\b', lower)]
        neg_hit = [w for w in neg_set if re.search(r'\b' + w + r'\b', lower)]
        if pos_hit:
            detected["positive_poles"].extend(pos_hit)
        if neg_hit:
            detected["negative_poles"].extend(neg_hit)
    absolutist = [w for w in ABSOLUTIST_WORDS if w in lower]
    detected["absolutist_language"] = absolutist
    detected["has_absolutist"] = len(absolutist) > 0
    return detected


def score_contradiction_against_corpus(
    input_direction: dict,
    articles: list,
) -> dict:
    """
    Check whether found real-world articles express the OPPOSITE
    direction from the input claim. Count contradiction evidence.
    """
    if not articles:
        return {"contradiction_score": 0, "contradiction_articles": [], "contradiction_ratio": 0.0}

    input_pos = set(input_direction["positive_poles"])
    input_neg = set(input_direction["negative_poles"])

    contradictions = []
    confirmations  = []

    # CRITICAL FIX: Only check articles with meaningful similarity (same topic, recent).
    # Low-similarity articles are a DIFFERENT topic and must not count as contradictions.
    # e.g. old article "Iran blocks strait" (sim=0.03) should NOT contradict
    # today's news "Iran opens strait" (sim=0.18). They're different events.
    MIN_SIM_FOR_CONTRADICTION = 0.07
    relevant_articles = [a for a in articles[:30] if a.get("similarity", 0) >= MIN_SIM_FOR_CONTRADICTION]

    for art in relevant_articles[:15]:  # Only high-similarity articles
        art_lower = (art["title"] + " " + art["summary"]).lower()
        art_direction = detect_claim_direction(art_lower)
        art_pos = set(art_direction["positive_poles"])
        art_neg = set(art_direction["negative_poles"])

        # Contradiction: input says positive, article says negative (or vice versa)
        # on the SAME contradiction pair
        contradicted = False
        confirmed    = False
        for pos_set, neg_set in CONTRADICTION_PAIRS:
            input_says_pos = bool(input_pos & pos_set)
            input_says_neg = bool(input_neg & neg_set)
            art_says_pos   = bool(art_pos & pos_set)
            art_says_neg   = bool(art_neg & neg_set)

            # Input says one thing, article says the opposite
            if (input_says_neg and art_says_pos) or (input_says_pos and art_says_neg):
                contradicted = True
                break
            if (input_says_pos and art_says_pos) or (input_says_neg and art_says_neg):
                confirmed = True

        if contradicted:
            contradictions.append({
                "title":      art["title"],
                "outlet":     art["outlet"],
                "url":        art["url"],
                "similarity": art["similarity"],
                "tier":       art["tier"],
            })
        elif confirmed:
            confirmations.append(art)

    total_checked = len(relevant_articles[:15])
    contradiction_ratio = len(contradictions) / total_checked if total_checked else 0

    return {
        "contradiction_score":    len(contradictions),
        "contradiction_articles": contradictions[:4],
        "confirmation_articles":  confirmations[:4],
        "contradiction_ratio":    round(contradiction_ratio, 3),
        "total_checked":          total_checked,
    }


# ══════════════════════════════════════════════════════════
# LINGUISTIC SIGNAL DATABASES
# ══════════════════════════════════════════════════════════
SENSATIONALISM = {
    "shocking","bombshell","explosive","devastating","stunning","incredible",
    "unbelievable","catastrophe","chaos","disaster","apocalypse","exposed",
    "revealed","leaked","conspiracy","fraud","hoax","cover-up","deep state",
    "exclusively","share this","wake up","sheeple","globalists","terrifying",
    "horrifying","outrageous","suppressed","banned","miracle","cure","secret",
    "doctors hate","big pharma","elites","cabal","plandemic","scamdemic",
    "false flag","agenda","puppet","nwo","new world order","breaking","urgent",
    "alert","massive","must read","they dont want","mainstream media",
    "dangerous truth","never told","end of the world","collapse overnight",
}
CITATION_PHRASES = {
    "said","according to","reported","confirmed","stated","announced","officials",
    "spokesperson","study","research","data shows","sources say","told reporters",
    "published","journal","university","institute","survey","poll","findings",
    "evidence","cited","quoted","showed that","concluded","found that",
    "experts say","scientists","researchers","ministry","government",
}
HEDGING_PHRASES = {
    "allegedly","reportedly","claimed","unverified","unconfirmed",
    "some believe","it is said","rumored","possibly","may have","could be",
    "appears to","seems to","thought to be",
}
CLICKBAIT_TRIGGERS = {
    "you won't believe","this will shock you","what happens next",
    "doctors don't want","one weird trick","they don't want you to know",
    "this changes everything","mind-blowing","find out why","number will shock",
}
CONSPIRACY_MARKERS = {
    "deep state","new world order","illuminati","chemtrails","flat earth",
    "microchip","5g causes","false flag","crisis actor","inside job","staged",
    "big pharma hiding","they are lying","government hiding",
    "plandemic","scamdemic","bioweapon","depopulation","mind control",
    "they dont want you","wake up sheeple","mainstream media lies",
}
CREDIBLE_SOURCE_VOCAB = {
    "reuters","associated press","bbc","npr","guardian","new york times",
    "washington post","university","professor","minister","secretary",
    "department","official","spokesperson","white house","parliament",
    "cdc","who","fda","nasa","united nations","european union",
}
STOPWORDS = {
    "the","a","an","is","in","on","at","to","of","and","or","but","for","with",
    "this","that","it","its","by","from","as","was","are","be","been","has","have",
    "had","not","no","he","she","they","we","you","i","my","his","her","our","their",
    "what","which","who","will","would","could","should","may","can","more","also",
    "than","up","out","about","after","before","into","over","just","new","one","two",
    "so","do","did","then","when","if","how","all","each","any","some","very","were",
    "there","here","these","those","such","both","during","between","same","own",
    "said","says","say","told","tell","has","had","its","than","them","then","other",
}

# ══════════════════════════════════════════════════════════
# TF-IDF (pure Python)
# ══════════════════════════════════════════════════════════
def tokenize(text: str) -> list:
    text = re.sub(r"[^a-zA-Z\s]", " ", text.lower())
    return [w for w in text.split() if w not in STOPWORDS and len(w) > 2]

def tfidf_vector(toks, df, N):
    tf = Counter(toks)
    total = len(toks) or 1
    return {t: (c/total)*math.log((N+1)/(df.get(t,0)+1)) for t,c in tf.items()}

def cosine_sim(v1, v2):
    common = set(v1) & set(v2)
    if not common: return 0.0
    dot = sum(v1[k]*v2[k] for k in common)
    mag = math.sqrt(sum(x**2 for x in v1.values())) * math.sqrt(sum(x**2 for x in v2.values()))
    return dot/mag if mag else 0.0

def strip_html(raw):
    return re.sub(r"\s+"," ", re.sub(r"<[^>]+>"," ", raw or "")).strip()

# ══════════════════════════════════════════════════════════
# NEWS FETCHING
# ══════════════════════════════════════════════════════════
def extract_search_query(text, max_terms=6):
    tokens = tokenize(text)
    if not tokens: return text[:100]
    freq = Counter(tokens)
    scored = {t: freq[t]*math.log(1+len(tokens)/freq[t]) for t in freq}
    top = sorted(scored, key=scored.get, reverse=True)[:max_terms]
    phrases = re.findall(r'"([^"]{4,60})"', text)
    return " ".join(phrases[:1] + top)

def build_gnews_url(query, lang, country):
    q = urllib.parse.quote(query)
    ceid = f"{country}:{lang.split('-')[0]}"
    return f"https://news.google.com/rss/search?q={q}&hl={lang}&gl={country}&ceid={ceid}"

def build_gdelt_url(query):
    q = urllib.parse.quote(query)
    return (f"https://api.gdeltproject.org/api/v2/doc/doc"
            f"?query={q}&mode=artlist&maxrecords=25&format=json&timespan=14d&sort=relevance")

def _outlet_tier(outlet):
    ol = outlet.lower()
    if any(t in ol for t in TIER1): return 1
    if any(t in ol for t in TIER2): return 2
    return 3

def _extract_outlet(text):
    parts = re.split(r" [-–|] ", text)
    return parts[-1].strip() if len(parts) > 1 else text[:40]

async def search_gnews(client, query):
    tasks = [client.get(build_gnews_url(query, lang, country), headers=HEADERS)
             for _, lang, country in GNEWS_EDITIONS]
    responses = await asyncio.gather(*tasks, return_exceptions=True)
    articles = []
    for (name,_,_), resp in zip(GNEWS_EDITIONS, responses):
        if isinstance(resp, Exception) or resp.status_code != 200: continue
        try:
            feed = feedparser.parse(resp.text)
            for entry in feed.entries[:8]:
                title   = strip_html(entry.get("title",""))
                summary = strip_html(entry.get("summary",""))
                if not title: continue
                outlet = _extract_outlet(entry.get("source",{}).get("title","") or title)
                articles.append({
                    "source": f"Google News ({name})", "outlet": outlet,
                    "title": title, "summary": summary[:400],
                    "url": entry.get("link",""), "published": entry.get("published",""),
                    "text": f"{title}. {summary}", "tier": _outlet_tier(outlet),
                })
        except: continue
    return articles

async def search_gdelt(client, query):
    try:
        resp = await client.get(build_gdelt_url(query), headers=HEADERS, timeout=15)
        if resp.status_code != 200: return []
        data = resp.json()
        articles = []
        for art in data.get("articles",[]):
            title = art.get("title","")
            if not title: continue
            domain = art.get("domain","")
            articles.append({
                "source": "GDELT Global", "outlet": domain, "title": title,
                "summary": "", "url": art.get("url",""),
                "published": art.get("seendate",""),
                "text": title, "tier": _outlet_tier(domain),
            })
        return articles
    except: return []

async def search_static_rss(client):
    tasks = [client.get(url, headers=HEADERS) for _, url in STATIC_FEEDS]
    responses = await asyncio.gather(*tasks, return_exceptions=True)
    articles = []
    for (outlet,_), resp in zip(STATIC_FEEDS, responses):
        if isinstance(resp, Exception) or resp.status_code != 200: continue
        try:
            feed = feedparser.parse(resp.text)
            for entry in feed.entries[:15]:
                title   = strip_html(entry.get("title",""))
                summary = strip_html(entry.get("summary", entry.get("description","")))
                if not title: continue
                articles.append({
                    "source": "Static RSS", "outlet": outlet, "title": title,
                    "summary": summary[:400], "url": entry.get("link",""),
                    "published": entry.get("published",""),
                    "text": f"{title}. {summary}", "tier": _outlet_tier(outlet),
                })
        except: continue
    return articles

def deduplicate(articles):
    seen, out = set(), []
    for a in articles:
        key = re.sub(r"\s+"," ", a["title"].lower().strip())[:80]
        if key not in seen:
            seen.add(key)
            out.append(a)
    return out

# ══════════════════════════════════════════════════════════
# LINGUISTIC ANALYSIS
# ══════════════════════════════════════════════════════════
def analyze_linguistics(text):
    words  = text.split()
    total  = len(words) or 1
    lower  = text.lower()
    tokens = {w.lower().strip(".,!?;:\"'()") for w in words}
    sents  = [s.strip() for s in re.split(r"[.!?]", text) if s.strip()]

    caps_words   = sum(1 for w in words if w.isupper() and len(w) > 2)
    exclamations = text.count("!")
    questions    = text.count("?")
    ellipses     = text.count("...")
    all_caps_pct = caps_words / total

    sens_hits       = tokens & SENSATIONALISM
    citation_hits   = sum(1 for p in CITATION_PHRASES    if p in lower)
    hedging_hits    = sum(1 for p in HEDGING_PHRASES      if p in lower)
    clickbait_hits  = sum(1 for p in CLICKBAIT_TRIGGERS   if p in lower)
    conspiracy_hits = sum(1 for p in CONSPIRACY_MARKERS   if p in lower)
    credible_hits   = sum(1 for p in CREDIBLE_SOURCE_VOCAB if p in lower)

    ne_set = set()
    for sent in sents:
        ws = sent.split()
        for w in ws[1:]:
            if w and w[0].isupper() and len(w) > 2 and w.isalpha():
                ne_set.add(w)

    avg_sent_len  = sum(len(s.split()) for s in sents) / (len(sents) or 1)
    lex_diversity = len(set(tokenize(text))) / total if total else 0
    num_density   = len(re.findall(r"\b\d+[\.,]?\d*\s*%?\b", text)) / total

    # Absolutist language check
    abs_hits = [w for w in ABSOLUTIST_WORDS if w in lower]
    # Single absolutist words only count if ALSO combined with heavy sensationalism
    abs_single_hits = [w for w in ABSOLUTIST_SINGLE if re.search(r'\b' + re.escape(w) + r'\b', lower)]

    sensationalism_score = min(10.0, round(
        all_caps_pct*30 + exclamations*2.5 + (len(sens_hits)/total)*80
        + clickbait_hits*3 + conspiracy_hits*2.5 + ellipses*0.5,
        1,
    ))
    # Citation signals are discounted when text is highly sensational
    # A fake article using "experts say" in a panic headline is not journalistic attribution
    citation_discount = 1.0 if sensationalism_score < 5 else (0.4 if sensationalism_score < 7 else 0.1)
    effective_citations = citation_hits * citation_discount
    credibility_score = min(10.0, round(
        effective_citations*1.8 + credible_hits*2.0 + len(ne_set)*0.2
        + num_density*15 + avg_sent_len*0.15,
        1,
    ))
    pos = sum(1 for w in tokens if w in {"great","good","excellent","positive","improve","success"})
    neg = sum(1 for w in tokens if w in {"bad","terrible","crisis","danger","threat","attack","fail","collapse","destroy"})
    sentiment_bias = round((neg - pos) / (pos + neg + 1), 3)

    return {
        "word_count":              total,
        "sentence_count":          len(sents),
        "caps_ratio":              round(all_caps_pct, 3),
        "exclamations":            exclamations,
        "sensationalism_words":    sorted(list(sens_hits))[:8],
        "sensationalism_score":    sensationalism_score,
        "citation_signals":        citation_hits,
        "effective_citation_signals": round(effective_citations, 2),
        "hedging_phrases":         hedging_hits,
        "clickbait_signals":       clickbait_hits,
        "conspiracy_markers":      conspiracy_hits,
        "credible_source_signals": credible_hits,
        "named_entities":          len(ne_set),
        "named_entity_list":       sorted(list(ne_set))[:12],
        "avg_sentence_length":     round(avg_sent_len, 1),
        "lexical_diversity":       round(lex_diversity, 3),
        "number_density":          round(num_density, 4),
        "sentiment_bias":          sentiment_bias,
        "credibility_score":       credibility_score,
        "absolutist_language":     abs_hits,
        "specific_claim_count":    count_specific_claims(text),
        "exaggeration_count":      count_exaggeration(text),
        "anonymous_source_count":  count_anonymous_sources(text),
        "conspiracy_journalism":   count_conspiracy_journalism(text),
    }

def classify_agreement(sim, tier):
    t = 0.10 if tier == 1 else 0.13
    r = 0.04 if tier == 1 else 0.05
    if sim >= t: return "CONFIRMS"
    if sim >= r: return "RELATED"
    return "UNRELATED"

def analyze_agreement(scored):
    confirms  = [a for a in scored if a["agreement"] == "CONFIRMS"]
    related   = [a for a in scored if a["agreement"] == "RELATED"]
    t1c = [a for a in confirms if a["tier"] == 1]
    t1r = [a for a in related  if a["tier"] == 1]
    return {
        "confirms_count":      len(confirms),
        "related_count":       len(related),
        "unrelated_count":     len([a for a in scored if a["agreement"] == "UNRELATED"]),
        "tier1_confirms":      len(t1c),
        "tier1_related":       len(t1r),
        "top_confirming":      confirms[:4],
        "top_related":         related[:3],
        "confirming_outlets":  list({a["outlet"] for a in confirms})[:8],
        "max_similarity":      max((a["similarity"] for a in scored), default=0.0),
        "avg_sim_top5":        sum(a["similarity"] for a in scored[:5])/min(5,len(scored)) if scored else 0.0,
    }

# ══════════════════════════════════════════════════════════
# EXPLANATION GENERATOR
# ══════════════════════════════════════════════════════════
_SUMMARIES = {
    "FAKE": [
        "Extreme sensationalism markers, zero journalistic sourcing, and contradicting real-world evidence mark this as misinformation.",
        "Global news search found sources that directly contradict this claim, while linguistic analysis detected fabrication patterns.",
        "The specific claim conflicts with what credible outlets are reporting — this appears to be deliberately false or manipulative.",
    ],
    "REAL": [
        "Multiple credible outlets worldwide report consistent facts aligning with this claim.",
        "Cross-referencing with live global news confirms this story aligns with verified international reporting.",
        "The claim is corroborated by real-world coverage from established outlets across multiple countries.",
    ],
    "MISLEADING": [
        "The underlying event is real, but the framing significantly distorts what credible sources actually report.",
        "Related real news exists, but the narrative presented here diverges from how credible outlets cover the same topic.",
        "Real-world sources cover a related story with contradicting details — this uses a real topic to push a false narrative.",
    ],
    "UNVERIFIED": [
        "Insufficient global news coverage found to confirm or deny this specific claim.",
        "The topic appears in news discourse but the specific claims lack corroboration from reliable sources.",
        "Could not strongly match this claim against current worldwide reporting — treat with caution.",
    ],
}

def generate_explanation(vd, ling, agr, contradiction, query, total_searched):
    verdict = vd["verdict"]
    seed    = int(hashlib.md5(query[:40].encode()).hexdigest(),16) % 10000
    random.seed(seed)
    summary = random.choice(_SUMMARIES[verdict])

    # Contradiction note
    c_note = ""
    if contradiction["contradiction_score"] >= 1:
        c_arts = contradiction["contradiction_articles"]
        c_outlets = [a["outlet"] for a in c_arts[:2]]
        c_note = (f" IMPORTANT: {contradiction['contradiction_score']} found article(s) "
                  f"(e.g. {', '.join(c_outlets) or 'unknown'}) appear to report the OPPOSITE "
                  f"of what this text claims (contradiction ratio: {contradiction['contradiction_ratio']:.0%}).")

    sens_words = ling["sensationalism_words"]
    abs_words  = ling.get("absolutist_language",[])
    headline_analysis = (
        f"The text ({ling['word_count']} words) shows "
        f"{'elevated ALL-CAPS (' + str(round(ling['caps_ratio']*100,1)) + '%)' if ling['caps_ratio'] > 0.06 else 'no caps abuse'}, "
        f"{ling['exclamations']} exclamation mark(s). "
        f"{'Sensationalism triggers: ' + ', '.join(sens_words[:4]) + '.' if sens_words else 'No major sensationalism.'} "
        f"{'Absolutist language detected: ' + ', '.join(abs_words[:3]) + '.' if abs_words else ''} "
        f"Citation signals: {ling['citation_signals']}."
    )

    t1c        = agr["tier1_confirms"]
    all_c      = agr["confirms_count"]
    outlets    = ", ".join(agr["confirming_outlets"][:4]) or "none"
    content_analysis = (
        f"Active global search across Google News (8 editions) + GDELT scanned {total_searched} articles.{c_note} "
        f"Tier-1 outlet confirmations: {t1c} ({outlets}). "
        f"Total related articles: {all_c + agr['related_count']}. "
        f"Peak TF-IDF similarity: {agr['max_similarity']:.4f}. "
        f"Credibility composite: {vd['_comp']['total']:.1f}/100."
    )

    # Flags
    red_flags = []
    overrides = vd.get("override_rules_triggered", {})
    if overrides.get("hard_fake_language"):
        red_flags.append(f"OVERRIDE: Sensationalism {ling['sensationalism_score']}/10 + {ling['exclamations']} exclamations + zero citations → cannot be credible")
    if overrides.get("hard_contradiction") or overrides.get("misleading_contradiction"):
        red_flags.append(f"CONTRADICTION: {contradiction['contradiction_score']} source(s) report the OPPOSITE of this claim ({contradiction['contradiction_ratio']:.0%} contradiction rate)")
    if overrides.get("hard_absolutist"):
        red_flags.append(f"Absolutist language detected: '{', '.join(abs_words[:3])}' — real news never uses absolutes this way")
    if agr["confirms_count"] == 0 and agr["related_count"] == 0:
        red_flags.append("Zero worldwide sources found covering this specific claim")
    if ling["sensationalism_score"] >= 5:
        red_flags.append(f"High sensationalism score ({ling['sensationalism_score']}/10)")
    if ling["caps_ratio"] > 0.07:
        red_flags.append(f"Excessive capitalization ({ling['caps_ratio']*100:.1f}%)")
    if ling["exclamations"] >= 2:
        red_flags.append(f"{ling['exclamations']} exclamation marks — manufactured urgency")
    if ling["conspiracy_markers"] >= 1:
        red_flags.append(f"{ling['conspiracy_markers']} conspiracy-adjacent phrase(s)")
    if ling["citation_signals"] == 0:
        red_flags.append("Zero journalistic attribution — no 'according to / sources say'")
    if abs_words:
        red_flags.append(f"Absolutist claims: {', '.join(abs_words[:3])}")

    green_flags = []
    if t1c >= 1:
        green_flags.append(f"{t1c} Tier-1 outlet(s) confirm this story: {outlets}")
    if t1c >= 2:
        green_flags.append("Multiple independent credible outlets corroborate the claim")
    if ling["citation_signals"] >= 2:
        green_flags.append(f"{ling['citation_signals']} journalistic citation signals")
    if ling["credible_source_signals"] >= 1:
        green_flags.append("Text references credible institutions or named officials")
    if agr["max_similarity"] >= 0.08:
        green_flags.append(f"Strong TF-IDF similarity to verified articles ({agr['max_similarity']:.4f})")
    if ling["named_entities"] >= 3:
        green_flags.append(f"{ling['named_entities']} named entities — specific, verifiable claims")
    if ling["sensationalism_score"] < 3:
        green_flags.append("Low sensationalism — measured, non-hysterical tone")
    if ling["conspiracy_markers"] == 0:
        green_flags.append("No conspiracy-language markers detected")
    if not abs_words:
        green_flags.append("No absolutist language — appropriately hedged claims")

    return {
        "summary":               summary,
        "headline_analysis":     headline_analysis,
        "content_analysis":      content_analysis,
        "red_flags":             red_flags[:7],
        "green_flags":           green_flags[:6],
        "search_query_used":     query,
        "contradiction_details": contradiction,
    }

# ══════════════════════════════════════════════════════════
# REQUEST MODEL + ENDPOINT
# ══════════════════════════════════════════════════════════
class AnalyzeRequest(BaseModel):
    text: str
    @validator("text")
    def validate(cls, v):
        v = v.strip()
        if len(v) < 15: raise ValueError("Text must be at least 15 characters")
        return v

@app.post("/analyze")
async def analyze(req: AnalyzeRequest):
    search_query = extract_search_query(req.text)

    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        gnews_arts, gdelt_arts, static_arts = await asyncio.gather(
            search_gnews(client, search_query),
            search_gdelt(client, search_query),
            search_static_rss(client),
        )

    all_articles = deduplicate(gnews_arts + gdelt_arts + static_arts)
    if not all_articles:
        raise HTTPException(503, "Could not fetch any news sources. Check internet connection.")

    # TF-IDF vectorise all articles + query
    corpus_texts = [a["text"] for a in all_articles]
    N = len(corpus_texts)
    tokenized = [tokenize(t) for t in corpus_texts]
    df = Counter()
    for toks in tokenized: df.update(set(toks))

    corpus_vecs = [tfidf_vector(toks, df, N) for toks in tokenized]
    query_toks  = tokenize(req.text)
    query_vec   = tfidf_vector(query_toks, df, N)

    sims = [cosine_sim(query_vec, cv) for cv in corpus_vecs]
    for i, art in enumerate(all_articles):
        art["similarity"] = round(sims[i], 4)
        art["agreement"]  = classify_agreement(sims[i], art["tier"])

    all_articles.sort(key=lambda a: a["similarity"], reverse=True)

    # ── NEW: Claim contradiction analysis ─────────────────
    input_direction = detect_claim_direction(req.text)
    contradiction   = score_contradiction_against_corpus(input_direction, all_articles)

    # Agreement + linguistic
    agr  = analyze_agreement(all_articles)
    ling = analyze_linguistics(req.text)

    # Verdict
    vd  = compute_verdict(ling, agr, contradiction)
    exp = generate_explanation(vd, ling, agr, contradiction, search_query, len(all_articles))

    top_matches = [a for a in all_articles if a["agreement"] in ("CONFIRMS","RELATED")][:8]

    return {
        "verdict":                vd["verdict"],
        "confidence":             vd["confidence"],
        "factual_accuracy_score": vd["factual_accuracy_score"],
        "writing_quality_score":  vd["writing_quality_score"],
        "bias_score":             vd["bias_score"],
        **exp,
        "agreement_summary":      agr,
        "contradiction_analysis": contradiction,
        "input_claim_direction":  input_direction,
        "top_matches":            top_matches,
        "linguistics":            ling,
        "score_breakdown":        vd["_comp"],
        "override_rules":         vd.get("override_rules_triggered",{}),
        "search_query_used":      search_query,
        "articles_searched":      len(all_articles),
        "gnews_found":            len(gnews_arts),
        "gdelt_found":            len(gdelt_arts),
        "static_found":           len(static_arts),
        "sources_checked":        len({a["outlet"] for a in all_articles}),
        "analyzed_at":            datetime.utcnow().isoformat() + "Z",
        "engine":                 "TruthScan Active Search v5.0 (Zero API)",
    }

@app.get("/health")
async def health():
    return {"status":"ok","version":"5.0","engine":"active-search-zero-api",
            "new_in_v5":["claim contradiction engine","hard override rules","absolutist language detection"]}

@app.get("/")
async def root():
    return {"name":"TruthScan v5.0","engine":"RSS+GDELT+GNews+Contradiction Detection"}

# ══════════════════════════════════════════════════════════════════════════════
# EXTENDED SIGNAL DATABASES — v6
# ══════════════════════════════════════════════════════════════════════════════

SPECIFIC_CLAIM_PATTERNS = [
    r"within \d+\s*(days?|weeks?|months?|hours?)",
    r"\b\d+-day\b",
    r"\b\d+-hour\b",
    r"\b\d+-week\b",
    r"in the next \d+\s*(days?|weeks?|months?|hours?)",
    r"by (?:january|february|march|april|may|june|july|august|september|october|november|december)\b",
    r"\b\d+\s*(detained|hostages?|prisoners?|sailors?|soldiers?|americans?|civilians?)\b",
    r"\b\d+\s*(ships?|vessels?|warships?|drones?|missiles?)\b",
    r"\$\d+(?:\.\d+)?\s*(?:billion|million|trillion)",
    r"\b\d+(\.\d+)?\s*percent\b",
    r"\b\d{1,3}(\.\d+)?%\b",
    r"above \d+\s*percent",
    r"below \d+\s*percent",
    r"at least \d{3,}",
    r"contingent on",
    r"conditional on",
]

EXAGGERATION_MARKERS = {
    "total shutdown","total collapse","completely collapsed","entire industry",
    "wiped off the map","entire cities","airports are empty","global shutdown",
    "worldwide collapse","mass extinction","destroyed forever","end of travel",
    "worst since world war","deadliest in history","worst ever recorded",
    "no flights anywhere","all airlines","every airline","entire economy",
    "world economy destroyed","global trade ended","nothing left",
}

ANONYMOUS_SOURCE_SIGNALS = {
    "on condition of anonymity","who asked not to be named","who spoke anonymously",
    "sources familiar with","people familiar with","sources close to",
    "officials who spoke on","spoke on background","on background",
    "unidentified official","anonymous official",
}

CONSPIRACY_JOURNALISM_MARKERS = {
    # Forward order
    "leaked documents confirm","leaked documents show","leaked documents reveal",
    "whistleblower confirms","internal documents reveal","classified documents show",
    "secret memo reveals","secret report confirms","cover-up confirmed",
    "confirmed that the government","has been hiding the fact","suppressed by mainstream",
    # Reverse / alternate phrasings (common in real fake news writing)
    "confirmed through leaked","revealed by leaked","shown by leaked",
    "exposed by leaked","obtained by leaked","obtained leaked documents",
    "obtained internal documents","documents obtained by",
    "secret government documents","classified government memo",
    "frequencies that affect","mind-altering frequencies","mind control frequencies",
    "cognitive function","affect the brain","altering human","control population",
    "government is using","governments are using","being used to control",
    "5g network is being used","5g towers","chemtrail","chemtrails",
    "microchip vaccine","nano particles","nanobots","nanoparticles in",
    "pineal gland","third eye suppressed","fluoride conspiracy",
}

def count_specific_claims(text):
    lower = text.lower()
    return min(5, sum(len(re.findall(p, lower)) for p in SPECIFIC_CLAIM_PATTERNS))

def count_exaggeration(text):
    lower = text.lower()
    return sum(1 for m in EXAGGERATION_MARKERS if m in lower)

def count_anonymous_sources(text):
    lower = text.lower()
    return sum(1 for s in ANONYMOUS_SOURCE_SIGNALS if s in lower)

def count_conspiracy_journalism(text):
    lower = text.lower()
    return sum(1 for s in CONSPIRACY_JOURNALISM_MARKERS if s in lower)


# ══════════════════════════════════════════════════════════════════════════════
# VERDICT ENGINE v6 — World-Agreement Gate Architecture
# ══════════════════════════════════════════════════════════════════════════════
#
# CORE DESIGN CHANGE from v5:
#   v5 flaw: ling_score (25) + cons_score (15) + struct (12) + caps (5) = 52 pts
#            This alone hit the "credibility >= 45 → REAL" threshold without any
#            world confirmation. A perfectly-written fabrication = REAL. Wrong.
#
#   v6 fix:  World agreement is a GATE, not just a scoring component.
#            Linguistic quality ONLY adjusts confidence within a verdict bucket.
#            It can NEVER change UNVERIFIED → REAL or FAKE → REAL.
#
# VERDICT BUCKETS (determined by world agreement first):
#   GATE_NONE:     T1=0, confirms=0, low sim  → UNVERIFIED or FAKE (never REAL)
#   GATE_RELATED:  T1=0, confirms=0, some related → UNVERIFIED or MISLEADING
#   GATE_WEAK:     T1=0, confirms>=1, moderate sim → UNVERIFIED at best, maybe REAL (low conf)
#   GATE_SINGLE:   T1=1  → can be REAL or MISLEADING
#   GATE_STRONG:   T1>=2 → likely REAL, adjustments for misleading/fake
#
def compute_verdict(ling, agr, contradiction):
    max_sim   = agr["max_similarity"]
    t1c       = agr["tier1_confirms"]
    t1r       = agr["tier1_related"]
    all_c     = agr["confirms_count"]
    avg5      = agr["avg_sim_top5"]
    c_score   = contradiction["contradiction_score"]
    c_ratio   = contradiction["contradiction_ratio"]

    # ── Pull new v6 signals from ling dict ────────────────
    spec_claims   = ling.get("specific_claim_count", 0)
    exaggeration  = ling.get("exaggeration_count", 0)
    anon_sources  = ling.get("anonymous_source_count", 0)
    cons_journal  = ling.get("conspiracy_journalism", 0)
    effective_cit = ling.get("effective_citation_signals", ling["citation_signals"])

    # ── Bias estimate ─────────────────────────────────────
    sw = " ".join(ling.get("sensationalism_words", []))
    right = sum(1 for w in ["globalist","socialist","deep state","elites","patriot"] if w in sw)
    left  = sum(1 for w in ["corporate","inequality","climate","systemic","progressive"] if w in sw)
    bias  = min(10, right*3) if right > left else (max(-10,-left*3) if left > right else 0)

    # ── Linguistic quality score (0-25) ───────────────────
    # Used ONLY to adjust confidence within a bucket, never to change verdict
    ling_quality = max(0, min(25,
        25 - ling["sensationalism_score"]*2.2
        + effective_cit*2.0
        + ling["credible_source_signals"]*1.5
        - spec_claims*2.0          # specific unconfirmed claims reduce quality
        - anon_sources*3.0         # anonymous sources reduce quality
        - cons_journal*8.0         # conspiracy-journalism is strongly negative
    ))

    # ── Writing structure score (0-12) ────────────────────
    struct = 0.0
    if ling["word_count"] > 60:           struct += 2.5
    if ling["sentence_count"] > 2:        struct += 2.0
    if ling["named_entities"] > 2:        struct += 2.5
    if ling["avg_sentence_length"] > 10:  struct += 2.5
    if ling["number_density"] > 0.01:     struct += 2.5
    struct = min(12, struct)

    caps_score = max(0, 5 - ling["caps_ratio"]*35 - ling["exclamations"]*0.6)
    div_score  = min(3, len(agr["confirming_outlets"]) * 0.6)

    # ── Sub-scores for UI display ─────────────────────────
    factual_acc = round(min(100,
        (t1c * 30 + all_c * 15 + max_sim * 100 + ling_quality * 1.5)
    ))
    writing_q = round(min(100, struct*5 + caps_score*8 + ling_quality*2))

    # ══════════════════════════════════════════════════════
    # STEP 1: Determine WORLD GATE (primary verdict determinant)
    # ══════════════════════════════════════════════════════
    is_strongly_related = agr["related_count"] >= 3 and avg5 >= 0.05 and max_sim >= 0.05

    if t1c >= 2:
        gate = "STRONG"    # Multiple Tier-1 outlets confirm
    elif t1c >= 1:
        gate = "SINGLE"    # One Tier-1 outlet confirms
    elif all_c >= 1 and max_sim >= 0.10:
        gate = "WEAK"      # Non-T1 confirms with decent similarity
    elif is_strongly_related:
        gate = "RELATED"   # Related articles found, none confirm specifically
    else:
        gate = "NONE"      # Nothing found / no topic match

    # ══════════════════════════════════════════════════════
    # STEP 2: Hard disqualifiers (apply regardless of gate)
    # ══════════════════════════════════════════════════════
    is_fake_language  = (ling["sensationalism_score"] >= 7 and effective_cit < 0.5 and ling["exclamations"] >= 2)
    is_conspiracy     = (ling["conspiracy_markers"] >= 2 or cons_journal >= 1)
    is_contradicted   = (c_ratio >= 0.60 and max_sim > 0.10 and c_score >= 4)
    is_mildly_contradicted = (c_ratio >= 0.40 and max_sim > 0.08 and c_score >= 2)

    # Exaggeration: extreme outcome language on a topic that IS covered (but mildly)
    is_exaggerated    = (exaggeration >= 1 and (is_strongly_related or all_c >= 1))

    # Anonymous + Specific Claim — fabricated diplomatic leak signature
    # Topic IS real (T1 confirms topic) but DETAILS are anonymous-sourced
    # e.g. "45-day extension, 12 detained sailors, 72 hours" from anonymous officials
    is_anon_specific_claim = (anon_sources >= 1 and spec_claims >= 2)
    is_anon_specific_mild  = (anon_sources >= 1 and spec_claims >= 1 and ling["citation_signals"] <= 2)

    # ══════════════════════════════════════════════════════
    # STEP 3: VERDICT GATE RULES
    # Priority: hard disqualifiers > gate rules
    # ══════════════════════════════════════════════════════

    if is_fake_language or is_conspiracy:
        verdict    = "FAKE"
        confidence = max(65, min(95, 70 + int(ling["sensationalism_score"]*2) + ling["exclamations"]))

    elif gate == "NONE":
        # Zero world corroboration — CANNOT be REAL under any circumstances
        # Linguistic quality only affects whether it's UNVERIFIED vs FAKE
        if ling["conspiracy_markers"] >= 1 or ling["sensationalism_score"] >= 6:
            verdict, confidence = "FAKE", max(60, 75 - int(ling_quality))
        else:
            # Well-written but unconfirmed: UNVERIFIED (not REAL!)
            conf = max(42, min(72, 45 + int(ling_quality * 0.8) - spec_claims*5))
            verdict, confidence = "UNVERIFIED", conf

    elif gate == "RELATED":
        # Topic found in news, but specific claim not confirmed
        if is_exaggerated or ling["sensationalism_score"] >= 4:
            # Real topic + exaggerated claim = MISLEADING
            conf = max(52, min(82, 55 + int(ling_quality * 0.5)))
            verdict, confidence = "MISLEADING", conf
        elif spec_claims >= 2 and anon_sources >= 1:
            # Specific unverified claim + anonymous source = UNVERIFIED
            conf = max(45, min(68, 48 + int(ling_quality * 0.6) - spec_claims*3))
            verdict, confidence = "UNVERIFIED", conf
        else:
            # Related but unconfirmed
            conf = max(42, min(65, 45 + int(ling_quality * 0.7) - spec_claims*4))
            verdict, confidence = "UNVERIFIED", conf

    elif gate == "WEAK":
        # Non-T1 confirms, moderate similarity
        if is_exaggerated or is_mildly_contradicted:
            verdict, confidence = "MISLEADING", max(52, min(78, 55 + int(ling_quality*0.5)))
        elif ling_quality >= 15 and max_sim >= 0.12 and spec_claims == 0:
            verdict, confidence = "REAL", max(52, min(72, 55 + int(ling_quality)))
        else:
            conf = max(42, min(65, 45 + int(ling_quality*0.7) - spec_claims*3))
            verdict, confidence = "UNVERIFIED", conf

    elif gate == "SINGLE":
        # One Tier-1 confirms
        if is_contradicted:
            verdict, confidence = "FAKE", max(65, min(88, 70 + c_score*3))
        elif is_mildly_contradicted or is_exaggerated:
            verdict, confidence = "MISLEADING", max(58, min(82, 60 + int(ling_quality*0.5)))
        elif is_anon_specific_claim:
            # Real topic + specific claim from anonymous sources only = UNVERIFIED
            conf = max(48, min(68, 52 + int(ling_quality * 0.4) - spec_claims*4))
            verdict, confidence = "UNVERIFIED", conf
        elif ling["sensationalism_score"] >= 5:
            verdict, confidence = "MISLEADING", max(55, min(80, 58 + int(ling_quality*0.4)))
        else:
            conf = max(62, min(88, 70 + int(ling_quality * 0.8) - spec_claims*4))
            verdict, confidence = "REAL", conf

    else:  # gate == "STRONG" (T1 >= 2)
        if is_contradicted:
            verdict, confidence = "MISLEADING", max(65, min(88, 68 + c_score*2))
        elif is_anon_specific_claim:
            # Even with 3 T1 confirms: T1 articles confirm the TOPIC not the CLAIM
            # "45-day, 12 detained sailors, 72 hours" = anonymous-sourced specifics on real topic
            conf = max(50, min(70, 55 + int(ling_quality * 0.3) - spec_claims*4))
            verdict, confidence = "UNVERIFIED", conf
        elif is_anon_specific_mild:
            conf = max(48, min(72, 55 + int(ling_quality * 0.5) - spec_claims*3))
            verdict, confidence = "UNVERIFIED", conf
        elif is_exaggerated and ling["sensationalism_score"] >= 4:
            verdict, confidence = "MISLEADING", max(60, min(85, 63 + int(ling_quality*0.4)))
        elif ling["sensationalism_score"] >= 7:
            verdict, confidence = "MISLEADING", max(60, min(82, 62 + int(ling_quality*0.3)))
        else:
            conf = max(72, min(97, 78 + int(ling_quality * 0.8) + int(div_score*3)))
            verdict, confidence = "REAL", conf

    confidence = max(38, min(97, confidence))

    overrides = {
        "world_gate":              gate,
        "hard_fake_language":      is_fake_language,
        "hard_conspiracy":         is_conspiracy,
        "hard_contradiction":      is_contradicted,
        "mild_contradiction":      is_mildly_contradicted,
        "is_exaggerated":          is_exaggerated,
        "has_specific_claims":     spec_claims > 0,
        "has_anonymous_sources":   anon_sources > 0,
        "conspiracy_journalism":   cons_journal > 0,
        "anon_specific_claim":     is_anon_specific_claim,
        "anon_specific_mild":      is_anon_specific_mild,
    }

    return {
        "verdict":                verdict,
        "confidence":             confidence,
        "factual_accuracy_score": factual_acc,
        "writing_quality_score":  writing_q,
        "bias_score":             bias,
        "override_rules_triggered": overrides,
        "_comp": {
            "world_gate":       gate,
            "ling_quality":     round(ling_quality, 1),
            "structure":        round(struct, 1),
            "caps_abuse":       round(caps_score, 1),
            "source_diversity": round(div_score, 1),
            "spec_claims":      spec_claims,
            "exaggeration":     exaggeration,
            "anon_sources":     anon_sources,
            "total":            round(ling_quality + struct + caps_score + div_score, 1),
        },
    }


