"""Evaluation items (wording fixed in the 2026-10-21 design document)."""

# ---------------------------------------------------------------- ① time points
SCALE7 = [(-3, "非常に"), (-2, "かなり"), (-1, "やや"), (0, "どちらでもない"),
          (1, "やや"), (2, "かなり"), (3, "非常に")]

TP_ITEMS = [
    {"key": "a1", "group": "A", "label": "気持ちの状態", "neg": "つらい・苦しい", "pos": "楽・落ち着いている"},
    {"key": "a2", "group": "A", "label": "緊張の程度", "neg": "緊張・身構えている", "pos": "リラックスしている"},
    {"key": "a3", "group": "A", "label": "話す意欲", "neg": "話すのをためらう", "pos": "もっと話したい"},
    {"key": "b1", "group": "B", "label": "言葉の的確さ", "neg": "ずれていた", "pos": "自分の気持ちに合っていた"},
    {"key": "b2", "group": "B", "label": "気持ちへの影響", "neg": "気持ちが重くなった", "pos": "気持ちが軽くなった"},
    {"key": "b3", "group": "B", "label": "応答のしやすさ", "neg": "答えにくかった", "pos": "答えやすかった"},
]
TP_KEYS = [i["key"] for i in TP_ITEMS]
# ④ counsellor's prediction (2026-12-09): the same A items, scale and time point as the client's ①, asked about the client
KPRED_TITLE_A = "あなたの言葉（色付きの部分）を聞き終えた時点（クライエントが話し始める前）で、クライエント（役）はどのような状態だったと思いますか"

TP_GROUP_TITLES = {
    "A": "カウンセラーの言葉（色付きの部分）を聞き終えた時点（あなたが話し始める前）で、あなた（役）はどのような状態でしたか",
    "B": "直前のカウンセラーの言葉（色付きの部分）について、どう感じましたか",
}

REASONS = [
    ("understood", "わかってもらえたと感じた"),
    ("helpful", "役に立った・気づきがあった"),
    ("relieved", "気持ちが楽になった"),
    ("hurt", "気持ちがつらくなった"),
    ("misunderstood", "わかってもらえていないと感じた"),
    ("awkward", "話しにくくなった・違和感があった"),
    ("other", "その他"),
]
REASON_KEYS = [k for k, _ in REASONS]

# ---------------------------------------------------------------- 0–5 scale
SCALE6 = [(0, "全くない"), (1, "ほとんどない"), (2, "少し"), (3, "ある程度"), (4, "かなり"), (5, "非常に")]

# ---------------------------------------------------------------- ② client post-session
# sessions: which session numbers the item is shown in
CLIENT_FORM = [
    {"key": "q1", "type": "scale", "group": "肯定感", "label": "聴いてもらえた、わかってもらえたと感じた", "sessions": [1, 2, 3]},
    {"key": "q2", "type": "scale", "group": "肯定感", "label": "尊重されたと感じた", "sessions": [1, 2, 3]},
    {"key": "q3", "type": "scale", "group": "気づき・希望", "label": "新しい気づきや体験があった", "sessions": [1, 2, 3]},
    {"key": "q4", "type": "scale", "group": "気づき・希望", "label": "希望や期待を感じられた", "sessions": [1, 2, 3]},
    {"key": "q5", "type": "scale", "group": "取り組み", "label": "取り組みたかったことを扱えた", "sessions": [1, 2, 3]},
    {"key": "q6", "type": "scale", "group": "取り組み", "label": "一緒に考えながら取り組めた", "sessions": [1, 2, 3]},
    {"key": "q7", "type": "scale", "group": "リズム・スムーズさ", "label": "やりとりのリズムがあっていた", "sessions": [1, 2, 3]},
    {"key": "q8", "type": "scale", "group": "リズム・スムーズさ", "label": "居心地のよいやりとりだった", "sessions": [1, 2, 3]},
    {"key": "q9", "type": "scale", "group": "総合評価", "label": "全体として適切でよかった", "sessions": [1, 2, 3]},
    {"key": "q10", "type": "scale", "group": "総合評価", "label": "今回の相談は価値があった", "sessions": [1, 2, 3]},
    {"key": "q12", "type": "scale", "group": "", "label": "前回話したことを踏まえて話してもらえたと感じた", "sessions": [2, 3]},
    # nonverbal (added 2026-10-29 after expert advice): one item per channel — face, voice, nods/backchannels, pauses
    {"key": "q14", "type": "scale", "group": "表情・声", "label": "カウンセラーの表情で、話しやすくなった", "sessions": [1, 2, 3]},
    {"key": "q15", "type": "scale", "group": "表情・声", "label": "カウンセラーの声のトーンが心地よかった", "sessions": [1, 2, 3]},
    {"key": "q16", "type": "scale", "group": "表情・声", "label": "うなずきや相づちから、話についてきてくれていると感じた", "sessions": [1, 2, 3]},
    {"key": "q17", "type": "scale", "group": "表情・声", "label": "沈黙や間（ま）があっても、急かされずに話せた", "sessions": [1, 2, 3]},
    # shown last (keys unchanged so the data columns stay the same)
    {"key": "q11", "type": "scale", "group": "", "label": "今後もこのカウンセラーに相談したい", "sessions": [1, 2, 3]},
    {"key": "q13", "type": "scale", "group": "", "label": "役になりきって話すことができた", "sessions": [1, 2, 3]},
    {"key": "impression", "type": "text", "group": "", "label": "印象に残ったこと（自由記述・任意）", "sessions": [1, 2, 3], "optional": True},
]

# ---------------------------------------------------------------- ③ counselor post-session
COUNSELOR_FORM = [
    {"key": "a1", "type": "scale", "section": "A", "label": "クライエントは、聴いてもらえた・わかってもらえたと感じていた", "sessions": [1, 2, 3]},
    {"key": "a2", "type": "scale", "section": "A", "label": "クライエントに新しい気づきや体験があった", "sessions": [1, 2, 3]},
    {"key": "a3", "type": "scale", "section": "A", "label": "クライエントは、一緒に考えながら取り組めたと感じていた", "sessions": [1, 2, 3]},
    {"key": "a4", "type": "scale", "section": "A", "label": "クライエントにとって、今回の相談は価値があった", "sessions": [1, 2, 3]},
    {"key": "a5", "type": "scale", "section": "A", "label": "クライエントは、今後もこのカウンセラーに相談したいと思っている", "sessions": [1, 2, 3]},
    {"key": "c1", "type": "text", "section": "C", "label": "今回新たにわかった重要なこと", "sessions": [1, 2, 3]},
    {"key": "c2", "type": "text", "section": "C", "label": "クライエントの主訴・目標についての現時点での理解", "sessions": [1, 2, 3]},
    {"key": "c3", "type": "text", "section": "C", "label": "前回の未解決事項のうち、今回扱えた・解決したこと", "sessions": [2, 3]},
    {"key": "c4", "type": "text", "section": "C", "label": "未解決の事項", "sessions": [1, 2, 3]},
    {"key": "c5", "type": "text", "section": "C", "label": "次回確認したいこと・扱いたいこと", "sessions": [1, 2]},
    {"key": "d1", "type": "scale", "section": "D", "label": "クライエント役の話し方は自然で、実際の相談に近かった", "sessions": [1, 2, 3]},
    {"key": "d2", "type": "scale", "section": "D", "label": "クライエント役の設定や状態は、前回から一貫していた", "sessions": [2, 3]},
    {"key": "d3", "type": "text", "section": "D", "label": "不自然だった点（任意）", "sessions": [1, 2, 3], "optional": True},
]
COUNSELOR_SECTIONS = {
    "A": "A. クライエントの評価の推測 ― クライエントは今回のセッションをどう感じていたと思いますか",
    "C": "C. セッション記録（各1〜3項目、箇条書きで可）",
    "D": "D. ロールプレイの質",
}


def items_for(form, session_no):
    return [i for i in form if session_no in i["sessions"]]


def validate_form(form, session_no, data):
    """Return list of missing item labels (empty list = complete)."""
    missing = []
    for it in items_for(form, session_no):
        if it.get("optional"):
            continue
        v = data.get(it["key"])
        if it["type"] == "scale":
            if not isinstance(v, int) or not (0 <= v <= 5):
                missing.append(it["label"])
        else:
            if not isinstance(v, str) or not v.strip():
                missing.append(it["label"])
    return missing
