"""Larkmoor Sales Assistant Kickoff: the build script, and the deck's source of truth. Never hand-edit the pptx;
change this file and rebuild.

    $PY build.py [--out kickoff-deck.pptx]
    $PY ~/.claude/skills/deck/gates/run_all.py --deck kickoff-deck.pptx
    $PY ~/.claude/skills/deck/scripts/render.py kickoff-deck.pptx         # then read every slide

Cut from the accepted proposal deck of 3 Dec 2026 (../../../larkmoor-proposal) and retold with what was built.
Sources: the workshop problem statement, docs/prd.md, docs/sad.md and docs/project-plan.md. Business figures were
measured from the data pack on 3 Dec 2026; evaluation figures are MLflow run 6e96c4cab472483791481d1bc9a92d3e
(commit cd2764a, 11 Dec 2026).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL = Path("~/.claude/skills/deck").expanduser()
sys.path.insert(0, str(SKILL / "kit"))

from pptx import Presentation  # noqa: E402

from deckkit import arch, arch_flow, arch_seq, charts, compose, devices, exhibits, package, prims, stacks, tables, tag  # noqa: E402,E501
from deckkit.canvas import Box, for_deck  # noqa: E402
from deckkit.glyphs import glyph  # noqa: E402
from deckkit.text import Para, Run, need_height, textbox, title, title_runs  # noqa: E402
from deckkit.theme import Theme  # noqa: E402

HERE = Path(__file__).resolve().parent
CV = for_deck(json.loads((HERE / "deck.json").read_text(encoding="utf-8")))
C = CV.content
GAP = 0.30
DECK_TITLE = "Larkmoor Sales Assistant Kickoff"
DATE = "2026-12-11"

# Measured from the data pack (sales.csv weeks 6 Jan 2025 to 28 Sep 2026; a week counts in its week_start quarter).
FIGURES = {
    "fy25_net": "$40.9M",            # 40,868,028
    "quarters": [("Q1 FY25", 9.05), ("Q2 FY25", 10.59), ("Q3 FY25", 11.12), ("Q4 FY25", 10.10),
                 ("Q1 FY26", 10.03), ("Q2 FY26", 11.56), ("Q3 FY26", 11.79)],
    # MLflow run 6e96c4ca, 11 Dec 2026
    "brief": "13 of 13", "all": "32 of 34", "tables": "100%", "combined": "100%",
}


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[0])


def P(text, role="ink", size=11.0, bold=False, before=0.0, align="left"):
    return Para((Run(text, role, bold=bold, size=size),), space_before=before, align=align)


def heading(s, box, text, th, name, background="paper"):
    return textbox(s, box, [P(text, "ink-deep", 13, True)], name, th, anchor="top", background=background)


def lead_paras(items, *, head_pt=12.0, body_pt=11.0, gap=8.0, head_role="ink-deep", body_role="ink"):
    paras = []
    for k, (h, b) in enumerate(items):
        paras.append(P(h, head_role, head_pt, True, gap if k else 0.0))
        if b:
            paras.append(P(b, body_role, body_pt, False, 2.0))
    return paras


def lines(s, box, items, th, name, *, background="paper", anchor="top", **kw):
    head_role = kw.pop("head_role", "ink-deep" if background in ("paper", "card") else "paper")
    body_role = kw.pop("body_role", "ink" if background in ("paper", "card") else "paper")
    return textbox(s, box, lead_paras(items, head_role=head_role, body_role=body_role, **kw), name, th,
                   anchor=anchor, background=background)


def lines_h(items, w, th, **kw):
    return need_height(lead_paras(items, **kw), w, th)


def spread_lines(s, box, items, th, name, *, background="paper", **kw):
    """items set down the box with the slack shared between them."""
    gap = 8.0
    h = lines_h(items, box.w, th, gap=gap, **kw)
    if len(items) > 1:
        gap += max(0.0, (box.h - h) / (len(items) - 1) * 72 - 2)
    hh = lines_h(items, box.w, th, gap=gap, **kw)
    return lines(s, Box(box.x, box.y, box.w, hh), items, th, name, background=background, gap=gap, **kw)


# ============================================================================================ 1 cover

def cover(prs, th):
    devices.place(prs, "DL32", {
        "slot.kicker": "KICKOFF",
        "slot.headline": [Para(title_runs("Cited answers for Larkmoor Foods",
                                          ("Cited answers",)))],
        "slot.label": "Prepared for Larkmoor's leadership team",
        "slot.date": "December 2026",
        "slot.motif.1.icon": "file-text", "slot.motif.1.label": "Documents",
        "slot.motif.2.icon": "database", "slot.motif.2.label": "Sales data",
        "slot.motif.3.icon": "tag", "slot.motif.3.label": "Promotions",
        "slot.motif.hub.icon": "message-square", "slot.motif.hub.label": "One assistant",
    }, theme=th, archetype="cover", canvas=CV)


# ============================================================================================ 5 headline figures

def figures(prs, th, numbers):
    s = blank(prs)
    tag.tag(s, "headline-figures", "stat-band-column-rail")
    title(s, "A $40.9M business still answers its commercial questions by hand",
          keywords=("by hand",), canvas=CV, theme=th)
    band_h = 1.45
    stats = [(FIGURES["fy25_net"], "FY2025 net revenue", "measured"),
             ("40", "products in four categories", "measured"),
             ("60", "stores: 57 partners and 3 online", "measured"),
             ("134", "promotions since January 2025", "measured"),
             ("10", "company documents, one scanned", "measured")]
    names = compose.stat_band(s, Box(C.x, C.y, C.w, band_h), stats, name="stat", theme=th)
    numbers.update({n: {"value": v, "kind": k} for n, (v, _l, k) in zip(names, stats)})
    top = C.y + band_h + 0.30
    left = Box(C.x, top, 7.6, C.b - top)
    rail = Box(left.r + 0.45, top, C.r - left.r - 0.45, C.b - top)
    heading(s, Box(left.x, left.y, left.w, 0.30), "Net revenue by quarter, $M", th, "rev.head")
    cats = [c for c, _ in FIGURES["quarters"]]
    vals = [v for _, v in FIGURES["quarters"]]
    plot = charts.column(s, Box(left.x, left.y + 0.40, left.w, left.h - 0.40), cats, vals, subject="Q3 FY26",
                         fmt="{:.1f}", vmax=15, kind="measured", name="rev", theme=th)
    charts.annotate(plot, "Q3 FY26", "Peak quarter", side="above")
    heading(s, Box(rail.x, rail.y, rail.w, 0.30), "Where the answers live", th, "rail.head")
    spread_lines(s, Box(rail.x, rail.y + 0.45, rail.w, rail.h - 0.45), [
        ("Ten documents", "Policies, a distributor contract, plans, research and specs"),
        ("Five tables", "165,984 weekly rows of units, discounts and net revenue"),
        ("No link between them", "A combined answer means a person reads one and queries the other")],
        th, "rail.body")


# ============================================================================================ 6 problem framing

def problem(prs, th):
    s = blank(prs)
    tag.tag(s, "problem-framing", "three-source-columns")
    title(s, "The hardest questions need a policy page and a sales table at once",
          keywords=("policy page", "sales table"), canvas=CV, theme=th)
    cols = C.split_cols(3, GAP)
    data = [
        ("file-text", "The answer sits in a document", "ink-strong",
         [("Maximum discount on a Snacks promotion", "Doc 02, Trade promotion policy"),
          ("Shelf life of Puffwick Butter Popcorn", "Doc 07, Product specification catalog"),
          ("Hours to tell stores of a Class I recall", "Doc 08, recall procedure, scanned"),
          ("Top purchase driver in the 2026 research", "Doc 09, Consumer research summary")],
         ("What it needs", "Search that returns the page, including the scanned recall procedure")),
        ("database", "The answer sits in the sales data", "ink-strong",
         [("Total net revenue in Q2 FY2026", "Sales, summed by quarter"),
          ("Top region by net revenue in FY2025", "Sales joined to stores"),
          ("Kettle Chips units in the West, August 2026", "Sales, products and stores, by week"),
          ("Top three products in Q1 FY2026", "Sales joined to products")],
         ("What it needs", "Governed queries on one set of tables, with the period stated")),
        ("merge", "The answer needs both", "accent",
         [("Promotions that broke the promotion policy", "Doc 02 rules against promotions"),
          ("Revenue from products containing peanuts", "Doc 07 allergens against sales"),
          ("Products above their category price ceiling", "Doc 03 ceilings against products"),
          ("Northline's volume rebate for Q2 FY2026", "Doc 04 tiers against sales")],
         ("What it needs", "Document rules turned into tables and joined to sales, every time the same")),
    ]
    tab_h = 0.62
    for i, (g, head, fill, qs, (nh, nb)) in enumerate(data):
        col = cols[i]
        prims.block(s, Box(col.x, col.y, col.w, tab_h), fill=fill, name="col%d.head" % i, theme=th)
        glyph(s, g, Box(col.x + 0.18, col.y + 0.14, 0.34, 0.34), role="paper" if fill != "accent" else "on-accent",
              shape_name="col%d.glyph" % i)
        textbox(s, Box(col.x + 0.65, col.y, col.w - 0.8, tab_h),
                [P(head, "paper" if fill != "accent" else "on-accent", 13, True)], "col%d.title" % i, th,
                anchor="middle", background=fill)
        body = Box(col.x, col.y + tab_h + 0.12, col.w, col.h - tab_h - 0.12)
        prims.card(s, body, fill="card", name="col%d.card" % i, theme=th)
        textbox(s, Box(body.x + 0.22, body.y + 0.2, body.w - 0.44, 0.3),
                [P("Questions from the brief", "ink-muted", 10, True)], "col%d.label" % i, th, background="card")
        nh_in = lines_h([(nh, nb)], body.w - 0.44, th)
        nbox = Box(body.x + 0.22, body.b - 0.22 - nh_in, body.w - 0.44, nh_in)
        qtop = body.y + 0.62
        spread_lines(s, Box(body.x + 0.22, qtop, body.w - 0.44, nbox.y - 0.45 - qtop), qs, th, "col%d.qs" % i,
                     background="card", head_pt=11.5, body_pt=10.0, body_role="ink-muted")
        prims.hairline(s, (nbox.x, nbox.y - 0.15), (nbox.r, nbox.y - 0.15), name="col%d.rule" % i, theme=th)
        lines(s, nbox, [(nh, nb)], th, "col%d.need" % i, background="card")


# ============================================================================================ 8 offering pillars

def pillars(prs, th):
    s = blank(prs)
    tag.tag(s, "offering-pillars", "icon-cards-over-table")
    title(s, "Four products share one set of gold tables and one document index",
          keywords=("one set of gold tables",), canvas=CV, theme=th)
    label_w = 1.75
    cards = Box(C.x + label_w + 0.12, C.y, C.w - label_w - 0.12, 2.0)
    foot = compose.icon_cards(s, cards, [
        ("message-square", "Chat assistant", "Answers in plain English and names every source"),
        ("database-search", "Genie Agent", "Turns table questions into governed SQL"),
        ("plug", "MCP server", "The same two tools, from Claude"),
        ("layout-dashboard", "Dashboard", "Net revenue and promotions, with five filters")],
        name="pillar", theme=th)
    top = foot + 0.25
    tables.table(s, Box(C.x, top, C.w, C.b - top), ["", "Chat assistant", "Genie Agent", "MCP server", "Dashboard"], [
        ["Used by", "Commercial team", "Analysts, and the assistant", "Analysts in Claude", "Leadership"],
        ["Reached through", "Chat page and the /responses API", "Genie space in Databricks",
         "Databricks App, from Claude Code", "AI/BI dashboard with filters"],
        ["Answers from", "MCP server: documents and Genie", "Gold and reference tables",
         "Document index and Genie", "Gold tables"],
        ["Proved by", "13 of 13 brief questions in CI", "8 of 8 benchmark questions",
         "Both tools called from Claude Code", "Filtered figures match SQL"]],
        widths=[label_w, 2.6, 2.6, 2.6, 2.6], pt=11.0, name="pillar.table", theme=th)


# ============================================================================================ 10 coverage matrix

def coverage(prs, th, numbers):
    s = blank(prs)
    tag.tag(s, "coverage-matrix", "question-source-grid")
    title(s, "The latest evaluation answered all 13 brief questions with their sources",
          keywords=("all 13 brief questions",), canvas=CV, theme=th)
    left = Box(C.x, C.y, 8.75, C.h)
    panel = Box(left.r + 0.35, C.y, C.r - left.r - 0.35, C.h)
    prims.block(s, panel, fill="ink-deep", name="eval", theme=th)
    inner = Box(panel.x + 0.35, panel.y + 0.35, panel.w - 0.7, panel.h - 0.7)
    stats = [(FIGURES["brief"], "brief questions right, each with its source"),
             (FIGURES["all"], "questions right in the full evaluation set"),
             (FIGURES["combined"], "combined questions right")]
    hs = [prims.stat_height(s, inner.w, v, l, kind="measured", theme=th) for v, l in stats]
    gap = (inner.h - sum(hs)) / (len(stats) - 1)
    y = inner.y
    for k, ((v, l), h) in enumerate(zip(stats, hs)):
        prims.stat(s, Box(inner.x, y, inner.w, h), v, l, kind="measured", role="accent-bright",
                   background="ink-deep", label_role="paper", name="eval.stat%d" % k, theme=th)
        numbers["eval.stat%d" % k] = {"value": v, "kind": "measured"}
        y += h + gap
    rows = [("D1", "Maximum Snacks discount"), ("D2", "Butter Popcorn shelf life"),
            ("D3", "Class I recall notice"), ("D4", "Top purchase driver, 2026"),
            ("T1", "Net revenue, Q2 FY2026"), ("T2", "Top region, FY2025"),
            ("T3", "Kettle Chips units, West"), ("T4", "Top products, Q1 FY2026"),
            ("C1", "Q2 policy breaches"), ("C2", "Peanut product revenue"),
            ("C3", "Prices above ceiling"), ("C4", "Northline Q2 volume rebate"),
            ("X1", "Top competitor, West")]
    labels = ["%s  %s" % r for r in rows]
    cols = ["Document cited", "Table cited", "Rule from a document", "Declined"]
    U, N, D = "used", "none", "decline"
    cells = [[(U, "Doc 02"), N, N, N], [(U, "Doc 07"), N, N, N], [(U, "Doc 08"), N, N, N],
             [(U, "Doc 09"), N, N, N],
             [N, U, N, N], [N, U, N, N], [N, U, N, N], [N, U, N, N],
             [(U, "Doc 02"), U, (U, "Discounts"), N], [N, U, (U, "Allergens"), N],
             [N, U, (U, "Ceilings"), N], [N, U, (U, "Rebates"), N],
             [N, N, N, D]]
    legend = {U: ("check", "Used", "accent"), N: ("x", "Not used", "paper"), D: ("ban", "Declined", "ink-strong")}
    exhibits.cell_grid(s, left, labels, cols, cells, legend, row_w=3.2, gap=0.04, name="grid", theme=th)


# ============================================================================================ 11 worked example

def worked(prs, th, numbers):
    s = blank(prs)
    tag.tag(s, "worked-example", "four-hop-trace")
    title(s, "Two breaching promotions trace from a policy page to the sales data",
          keywords=("policy page", "sales data"), canvas=CV, theme=th)
    band_h = 1.35
    stats = [("2", "Q2 FY2026 promotions that broke the policy", "measured"),
             ("25%", "Brookfizz Ginger Ale discount, against a 20% Beverages maximum", "measured"),
             ("42 days", "Oat and Raisin Bars promotion, against a 28-day maximum", "measured")]
    names = compose.stat_band(s, Box(C.x, C.y, C.w, band_h), stats, name="stat", theme=th)
    numbers.update({n: {"value": v, "kind": k} for n, (v, _l, k) in zip(names, stats)})
    compose.stage_chain(s, Box(C.x, C.y + band_h + 0.3, C.w, C.h - band_h - 0.3), [
        ("Ask", "message-square", "The question", "Which Q2 FY2026 promotions broke the trade promotion policy?"),
        ("Read", "file-search", "The rule", "Doc 02, page 2: a maximum discount per category, at most 4 weeks"),
        ("Query", "database-search", "The promotions", "One row per promotion and rule, each marked Breach or Pass"),
        ("Answer", "circle-check", "The breaches", "PR-2026-022 on discount, PR-2026-028 on duration")],
        facts=[[("Tool", "Chat assistant"), ("Input", "Plain English"), ("Check", "Question in scope")],
               [("Built", "In the pipeline"), ("Source", "Doc 02, page 2"), ("Check", "Rows cite their page")],
               [("Tool", "Genie Agent"), ("Source", "Compliance table"), ("Check", "Quarter of the start")],
               [("Caveat", "6-week rule unchecked"), ("Cites", "Table and page"),
                ("Check", "Brief question C1")]],
        name="trace", theme=th)


# ============================================================================================ 12 decision logic

def routing(prs, th):
    s = blank(prs)
    tag.tag(s, "decision-logic", "question-to-four-lanes")
    title(s, "Every question routes to documents, tables, both or a decline",
          keywords=("both or a decline",), canvas=CV, theme=th)
    q = Box(C.x, C.y + C.h / 2 - 1.0, 2.45, 2.0)
    prims.block(s, q, fill="navy", name="q.block", theme=th)
    glyph(s, "message-circle", Box(q.x + 0.25, q.y + 0.25, 0.42, 0.42), role="paper", shape_name="q.glyph")
    textbox(s, Box(q.x + 0.25, q.y + 0.8, q.w - 0.5, q.h - 1.0),
            [P("A question in plain English", "paper", 13, True), P("The model picks the tool", "paper", 11, False, 4)],
            "q.text", th, background="navy")
    hub = Box(q.r + 0.3, q.y + q.h / 2 - 0.26, 0.52, 0.52)
    prims.circle(s, hub, fill="accent", name="router", theme=th)
    glyph(s, "split", hub.inset(0.12), role="on-accent", shape_name="router.glyph")
    prims.connect(s, (q.r, hub.y + hub.h / 2), (hub.x, hub.y + hub.h / 2), name="q.to.router", theme=th)
    lanes_x = hub.r + 0.55
    lane_box = Box(lanes_x, C.y, C.r - lanes_x, C.h)
    rows = lane_box.split_rows(4, 0.16)
    data = [
        ("file-text", "Documents", "ink-strong", "The answer is a fact in a policy, contract or plan",
         "Document search on the MCP server", "Document title and page"),
        ("database", "Sales data", "ink-strong", "The answer is a figure from the sales tables",
         "Genie Agent on the MCP server", "The table it read"),
        ("merge", "Both", "accent", "A document rule applied to sales figures",
         "Genie on a reference table built from the rule", "Table row and the rule's page"),
        ("ban", "Decline", "ink-deep", "Neither source holds the answer",
         "None: the reply says the information is not held", "What was searched"),
    ]
    lab_w = 2.15
    for i, (g, head, fill, rule, tool, cites) in enumerate(data):
        r = rows[i]
        lab = Box(r.x, r.y, lab_w, r.h)
        prims.block(s, lab, fill=fill, name="lane%d.label" % i, theme=th)
        on = "on-accent" if fill == "accent" else "paper"
        glyph(s, g, Box(lab.x + 0.2, lab.y + r.h / 2 - 0.17, 0.34, 0.34), role=on, shape_name="lane%d.glyph" % i)
        textbox(s, Box(lab.x + 0.68, lab.y, lab.w - 0.8, lab.h), [P(head, on, 13, True)], "lane%d.head" % i, th,
                anchor="middle", background=fill)
        body = Box(lab.r + 0.1, r.y, r.r - lab.r - 0.1, r.h)
        prims.card(s, body, fill="card", name="lane%d.card" % i, theme=th)
        cw = (body.w - 0.4) / 3
        for k, (lbl, txt) in enumerate((("Rule", rule), ("Tool", tool), ("Cites", cites))):
            textbox(s, Box(body.x + 0.2 + k * cw, body.y, cw - 0.15, body.h),
                    [P(lbl, "ink-muted", 10, True), P(txt, "ink", 11, False, 2)], "lane%d.%s" % (i, lbl.lower()), th,
                    anchor="middle", background="card")
        mid = hub.r + 0.18
        prims.elbow(s, [(hub.r, hub.y + hub.h / 2), (mid, hub.y + hub.h / 2), (mid, r.y + r.h / 2),
                        (lab.x, r.y + r.h / 2)], name="lane%d.route" % i, theme=th)


# ============================================================================================ 15 architecture L0

DBX = lambda part: stacks.mark("databricks", part)  # noqa: E731


def platform(prs, th):
    s = blank(prs)
    tag.tag(s, "layered-architecture", "l0-house")
    title(s, "One Databricks workspace holds every layer from source files to apps",
          keywords=("One Databricks workspace",), canvas=CV, theme=th)
    d = arch.Diagram("house", l0=True, grid=(3, 1), weights=[1.25, 9.9, 1.25], icon=0.40, head_air=0.12)
    d.group("src", "region", "Data pack", at=(0, 0, 1, 1), grid=(1, 3))
    d.node("csv", "glyph:file-spreadsheet", "Five tables", group="src", at=(0, 0))
    d.node("pdf", "glyph:file-text", "Ten PDFs", group="src", at=(0, 1))
    d.node("vol", DBX("volume"), "Volume", group="src", at=(0, 2))
    d.group("users", "region", "Users", at=(2, 0, 1, 1), grid=(1, 3))
    d.node("team", "glyph:users", "Commercial team", group="users", at=(0, 0))
    d.node("analyst", "glyph:user", "Analysts", group="users", at=(0, 1))
    d.node("leaders", "glyph:user", "Leadership", group="users", at=(0, 2))
    d.group("plat", "boundary", "Databricks workspace · one schema, one bundle target", at=(1, 0, 1, 1),
            grid=(5, 6), weights=[1.3, 2.2, 2.2, 2.6, 2.2], row_gap=[0.03] * 5)
    d.group("gov", "rail", "Governance", parent="plat", at=(0, 0, 1, 5), grid=(1, 3))
    d.node("uc", DBX("unity catalog"), "Unity Catalog", group="gov", at=(0, 0), size=0.34)
    d.node("sec", DBX("secret scope"), "Secret scope", group="gov", at=(0, 1), size=0.34)
    d.node("mlf", DBX("mlflow"), "MLflow", group="gov", at=(0, 2), size=0.34)
    d.group("ingest", "region", "Ingest", parent="plat", at=(1, 0, 1, 5), grid=(1, 2))
    d.node("lakeflow", DBX("lakeflow pipeline"), "Lakeflow pipeline", group="ingest", at=(0, 0))
    d.node("parse", DBX("document parse"), "Document parse", group="ingest", at=(0, 1))
    d.group("store", "region", "Store", parent="plat", at=(2, 0, 1, 5), grid=(1, 2))
    d.node("delta", DBX("delta table"), "Gold tables", group="store", at=(0, 0))
    d.node("search", DBX("ai search"), "AI Search index", group="store", at=(0, 1))
    d.group("answer", "region", "Answer", parent="plat", at=(3, 0, 1, 5), grid=(2, 2))
    d.node("nano", "vendor:azure/aimachinelearning/foundry-models", "gpt-4.1-nano", group="answer", at=(0, 0))
    d.node("genie", DBX("genie agent"), "Genie Agent", group="answer", at=(1, 0))
    d.node("serving", DBX("model serving"), "Model endpoint", group="answer", at=(0, 1))
    d.node("wh", DBX("sql warehouse"), "SQL warehouse", group="answer", at=(1, 1))
    d.group("serve", "region", "Serve", parent="plat", at=(4, 0, 1, 5), grid=(1, 3))
    d.node("chat", DBX("databricks app"), "Chat app", group="serve", at=(0, 0))
    d.node("mcp", DBX("mcp server"), "MCP server", group="serve", at=(0, 1))
    d.node("dash", DBX("ai/bi dashboard"), "Dashboard", group="serve", at=(0, 2))
    d.group("band", "band", "Delivery", parent="plat", at=(0, 5, 5, 1),
            grid=(4, 1))
    d.node("gitlab", DBX("gitlab"), "GitLab", group="band", at=(0, 0), caption="right", size=0.34)
    d.node("gci", DBX("gitlab ci"), "GitLab CI", group="band", at=(1, 0), caption="right", size=0.34)
    d.node("bundle", DBX("bundle"), "Bundle deploy", group="band", at=(2, 0), caption="right", size=0.34)
    d.node("py", DBX("python"), "pytest", group="band", at=(3, 0), caption="right", size=0.34)
    d.render(s, C, th, name="l0")


# ============================================================================================ 17 CI/CD

def cicd(prs, th):
    s = blank(prs)
    tag.tag(s, "process-flow", "arch-cicd")
    title(s, "Nothing reaches the workspace except through the GitLab pipeline",
          keywords=("GitLab pipeline",), canvas=CV, theme=th)
    spec = {
        "source": {"label": "GitLab project", "repo": ("repo", DBX("gitlab"), "GitLab", "main branch"),
                   "ci": ("ci", DBX("gitlab ci"), "GitLab CI", "every push"), "push": "git push"},
        "ci_gate": {"label": "pytest passes", "fail": "merge blocked"},
        "tooling": {"label": "Release job", "fact": "main only",
                    "registry": ("validate", DBX("bundle"), "Bundle", "validate"),
                    "pipeline": ("deploy", DBX("bundle"), "Bundle", "deploy"), "handoff": "valid",
                    "signer": ("sec", DBX("secret scope"), "Secret scope", "CI credentials"), "sign": "token"},
        "envs": [{"id": "ws", "label": "Workspace target", "fact": "one target",
                  "service": ("refresh", DBX("lakeflow pipeline"), "Lakeflow", "table refresh"),
                  "evidence": ("checks", DBX("delta table"), "Check tables", "row counts, chunks"), "evidence_label": "checks",
                  "deploy": "deploy"}],
        "gates": [{"kind": "quality", "label": "checks pass", "fail": "pipeline fails"}],
        "prod": {"label": "Live apps", "fact": "2 apps",
                 "waves": [("chat", DBX("databricks app"), "Chat app", "commercial team"),
                           ("mcp", DBX("mcp server"), "MCP server", "analysts")],
                 "bake": {"label": "smoke test", "fail": "pipeline fails"},
                 "monitor": ("eval", DBX("mlflow"), "MLflow", "13 brief questions"), "monitor_label": "evaluate"},
        "blocked": ("hand", DBX("databricks"), "Workspace UI", "hand deploy"),
        "digest": {"label": "commit", "text": "same sha"},
        "steps": ["Push a commit", "Validate the bundle", "Deploy and refresh", "Start the apps",
                  "Smoke test, then evaluate"],
        "keys": {"data": "Build or deploy", "feedback": "Fail exit"},
    }
    b = arch_flow.cicd(C, th, spec, name="cicd")
    arch_flow._put(b, ("py", DBX("python"), "Bundle tests", "pytest"), (2, 2), slot=(0, 2))
    b.edge("py", "validate", "pass")
    b.render(s)


# ============================================================================================ 18 gantt

DAYS = [("Thu", "3 Dec"), ("Fri", "4 Dec"), ("Mon", "7 Dec"), ("Tue", "8 Dec"), ("Wed", "9 Dec"),
        ("Thu", "10 Dec"), ("Fri", "11 Dec"), ("Mon", "14 Dec")]
PHASES = [  # name, first column, last column, fill, what
    ("Foundations", 1, 2, "ink-strong", "Repo, CI, pipeline, reference tables"),
    ("Answers", 3, 6, "accent", "Search, Genie, MCP server, chatbot"),
    ("Reach", 7, 7, "accent-deep", "Dashboard and evaluation"),
    ("Hand over", 8, 8, "navy", "Documents, video, submission"),
]
PHASE_GLYPHS = ["blocks", "message-square", "layout-dashboard", "handshake"]
GATES = [(2, "4 Dec · first deploy", "CI deploys from main, and row counts match the brief"),
         (5, "9 Dec · smoke test", "The chatbot answers a document, a table and a decline question"),
         (7, "11 Dec · evaluation", "13 of 13 brief questions right, or CI fails")]


def gantt(prs, th):
    s = blank(prs)
    tag.tag(s, "gantt", "week-grid-phase-bars-gates")
    title(s, "Two weeks in four phases, each closed by a check in CI",
          keywords=("Two weeks",), canvas=CV, theme=th)
    lab_w = 2.3
    grid = Box(C.x + lab_w, C.y, C.w - lab_w, C.h)
    cw = grid.w / len(DAYS)
    head_h = 0.55
    y0 = C.y + head_h + 0.15
    cw3 = (grid.w - 0.5) / 3
    card_h = max(need_height([P(h, "accent-ink", 12, True), P(b, "ink", 11, False, 4)], cw3 - 0.7, th)
                 for _w, h, b in GATES) + 0.34
    card_y = C.b - card_h
    row_h = (card_y - 0.75 - y0) / 4 - 0.06
    rows_b = y0 + 4 * (row_h + 0.05)
    prims.rect(s, Box(grid.x, y0 - 0.06, grid.w, rows_b - y0 + 0.06), fill="card", name="grid.field", theme=th)
    for k, (dow, day) in enumerate(DAYS):
        x = grid.x + k * cw
        textbox(s, Box(x + 0.05, C.y, cw - 0.1, head_h),
                [P(day, "ink-deep", 11, True, align="center"),
                 P(dow, "ink-muted", 10, False, 1, align="center")], "wk%d" % k, th, anchor="middle")
        if k:
            prims.hairline(s, (x, C.y + head_h + 0.05), (x, rows_b), role="hairline-soft", name="wk%d.rule" % k,
                           theme=th)
    for i, (name, a, b, fill, what) in enumerate(PHASES):
        y = y0 + i * (row_h + 0.05)
        glyph(s, PHASE_GLYPHS[i], Box(C.x, y + row_h / 2 - 0.15, 0.3, 0.3), role="accent", shape_name="ph%d.glyph" % i)
        textbox(s, Box(C.x + 0.42, y, lab_w - 0.55, row_h), [P(name, "ink-deep", 12, True),
                                                             P(what, "ink", 9, False, 1)],
                "ph%d.label" % i, th, anchor="middle")
        bar = Box(grid.x + (a - 1) * cw + 0.05, y + 0.05, (b - a + 1) * cw - 0.1, row_h - 0.1)
        prims.block(s, bar, fill=fill, name="ph%d.bar" % i, theme=th)
        on = "on-accent" if fill == "accent" else "paper"
        textbox(s, Box(bar.x + 0.12, bar.y, bar.w - 0.24, bar.h),
                [P("%s to %s" % (DAYS[a - 1][1], DAYS[b - 1][1]) if b > a else DAYS[a - 1][1], on, 10, True,
                   align="center")],
                "ph%d.weeks" % i, th, anchor="middle", background=fill)
    rail_y = y0 + 4 * (row_h + 0.05) + 0.1
    cboxes = Box(grid.x, card_y, grid.w, card_h).split_cols(3, 0.25)
    textbox(s, Box(C.x, C.b - card_h, lab_w - 0.15, 0.6), [P("Three checks", "ink-deep", 13, True),
                                                           P("Each run by CI", "ink-muted", 10, False, 1)],
            "gates.label", th, anchor="top")
    for k, (wk, head, body) in enumerate(GATES):
        gx = min(grid.x + wk * cw, grid.r - 0.3)
        ring = Box(gx - 0.14, rail_y - 0.04, 0.28, 0.28)
        prims.circle(s, ring, fill="accent", name="gate%d.ring" % k, theme=th)
        glyph(s, "flag", Box(ring.x + 0.07, ring.y + 0.07, 0.14, 0.14), role="on-accent", shape_name="gate%d.mark" % k)
        cb = cboxes[k]
        prims.card(s, cb, fill="card", line="rule-strong", name="gate%d.card" % k, theme=th)
        glyph(s, "flag", Box(cb.x + 0.18, cb.y + 0.17, 0.26, 0.26), role="accent", shape_name="gate%d.glyph" % k)
        textbox(s, Box(cb.x + 0.52, cb.y + 0.15, cb.w - 0.7, cb.h - 0.3),
                [P(head, "accent-ink", 12, True), P(body, "ink", 11, False, 4)], "gate%d.text" % k, th,
                anchor="top", background="card")
        tx = min(max(gx, cb.x + 0.3), cb.r - 0.3)
        mid_y = ring.b + (cb.y - ring.b) / 2
        if abs(gx - tx) < 0.02:
            prims.connect(s, (gx, ring.b), (gx, cb.y), role="rule-strong", name="gate%d.drop" % k, theme=th)
        else:
            prims.elbow(s, [(gx, ring.b), (gx, mid_y), (tx, mid_y), (tx, cb.y)], head="end", role="rule-strong",
                        name="gate%d.drop" % k, theme=th)


# ============================================================================================ 20 risks

def risks(prs, th):
    s = blank(prs)
    tag.tag(s, "reference-table", "risk-register")
    title(s, "Five risks carry an owner and a mitigation before the pilot",
          keywords=("owner and a mitigation",), canvas=CV, theme=th)
    tables.table(s, C, ["Risk", "Effect if missed", "Mitigation", "Owner", "Status"], [
        ["The model misreads a table", "A wrong answer with a real source", "Evaluation on every deploy, sources "
         "built in code, a document fallback", "Platform team", "Monitored"],
        ["A policy document changes", "Combined answers use the old rule", "Every rule row cites its page, so "
         "only that page's rows are rechecked", "Policy owners", "Open"],
        ["Every app user sees all data", "A wider rollout exposes figures", "Access limited to named groups, with "
         "per-user access designed", "Platform team", "Open"],
        ["Access needs grants outside the build", "Some users can't use Genie", "Dashboard and apps run with their "
         "own identities", "Workspace admins", "Requested"],
        ["A document fails to parse", "It drops out of search", "Three parse attempts, and the update fails if "
         "a document has no chunks", "Platform team", "Closed"]],
        widths=[2.5, 2.4, 4.1, 1.8, 1.6], cell_glyphs={"Closed": ("circle-check", "accent"),
                                                       "Open": ("circle-alert", "ink-muted"),
                                                       "Monitored": ("activity", "accent"),
                                                       "Requested": ("clock", "ink-muted")},
        name="risk.table", theme=th)


# ============================================================================================ 25 closing

def closing(prs, th):
    devices.place(prs, "DL35", {
        "slot.headline": [Para(title_runs("Three decisions start the pilot with the commercial team",
                                          ("Three decisions",)))],
        "slot.contact.1.label": "Where it runs",
        "slot.contact.1.line": "Larkmoor's Databricks workspace, deployed by GitLab CI",
        "slot.contact.2.label": "Decisions",
        "slot.contact.2.line.1": "Name the pilot users in the commercial team",
        "slot.contact.2.line.2": "Name an owner for each policy table",
        "slot.contact.2.line.3": "Keep gpt-4.1-nano or test a larger model",
        "slot.promise.icon": "message-square",
        "slot.promise": "Every answer names its source, or says it does not know",
    }, theme=th, archetype="closing", canvas=CV)


def vendor_media(deck: Path) -> dict:
    import hashlib
    import zipfile
    table = json.loads((SKILL / "kit" / "assets" / "vendor_hashes.json").read_text(encoding="utf-8"))["keys"]
    keys = {h: k for k, sizes in table.items() for h in sizes.values()}
    out = {}
    with zipfile.ZipFile(deck) as z:
        for n in sorted(z.namelist()):
            if n.startswith("ppt/media/"):
                h = hashlib.sha256(z.read(n)).hexdigest()
                if h in keys:
                    out[h] = "official vendor mark %s, byte-verified by P22 against vendor_hashes.json" % keys[h]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "kickoff-deck.pptx"))
    ap.add_argument("--theme", default=str(SKILL / "themes" / "sigmoid.json"))
    a = ap.parse_args()
    th = Theme.load(a.theme)
    prs = Presentation(str(SKILL / "kit" / "assets" / "base-wide.pptx"))
    prims.bind(th)
    numbers: dict = {}
    cover(prs, th)
    figures(prs, th, numbers)
    problem(prs, th)
    pillars(prs, th)
    routing(prs, th)
    worked(prs, th, numbers)
    platform(prs, th)
    cicd(prs, th)
    gantt(prs, th)
    coverage(prs, th, numbers)
    risks(prs, th)
    closing(prs, th)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sha = package.save(prs, out, title=DECK_TITLE, theme=th,
                       manifest={"numbers": numbers, "charts": charts.records(prs)}, overwrite=True, date=DATE)
    print("OK %s sha256 %s" % (out, sha[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
