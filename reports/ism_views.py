# -*- coding: utf-8 -*-
"""ISM 제조업 보고서의 '필수 관점' 숫자를 한 번에 뽑는다 (2026-12-02).

사용자가 11월분 증권사 요약(모건스탠리·골드만)을 붙여 주며 "이런 관점 꼭 챙겨서 앞으로 보고서 업데이트해줘, 잊지 말고"라고 했다.
그 요약이 본 것 가운데 우리 자료(ISMM_*.csv · MANEMP)로 계산되는 것을 전부 여기서 낸다 — 에이전트는 이 출력을 그대로 옮겨 쓴다.
    python reports/ism_views.py            # 최신 달
    python reports/ism_views.py 2026-10    # 지난 달 다시 보기
원문에서만 나오는 것(가격이 올랐다는 응답 비율, 원자재 가격 상승·공급 부족 목록, 업종)은 .claude/src_cache/ism_<YYYY-MM>.txt 에서 읽는다.
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SUB = [("PMI", "PMI"), ("NEWORD", "신규주문"), ("PROD", "생산"), ("EMP", "고용"), ("SUPDEL", "공급자 납기"), ("INV", "재고"),
       ("CUSTINV", "고객 재고"), ("PRICES", "가격"), ("BACKLOG", "수주잔고"), ("EXPORT", "수출 신규주문"), ("IMPORT", "수입")]
EX_DELIV = ("NEWORD", "PROD", "EMP", "INV")      # 공급자 납기를 뺀 대체 지수 = 나머지 네 항목 평균


def load(name):
    p = os.path.join(DATA, name + ".csv")
    out = {}
    if not os.path.exists(p):
        return out
    with io.open(p, encoding="utf-8-sig") as f:
        for line in f:
            a = line.strip().split(",")
            if len(a) >= 2 and a[1] not in ("", "."):
                try:
                    out[a[0][:7]] = float(a[1])
                except ValueError:
                    pass
    return out


def prev_month(k, n=1):
    y, m = int(k[:4]), int(k[5:7])
    m -= n
    while m <= 0:
        m += 12
        y -= 1
    return "%04d-%02d" % (y, m)


def ym(k):
    return "%s년 %d월" % (k[:4], int(k[5:7]))


def side_streak(s, k):
    """k 달까지 50 위(또는 아래)에 연속으로 있은 개월 수 · 그 구간이 시작된 달 · 자료가 거기서 끊겼는지 · 그 전 같은 쪽 마지막 달"""
    if k not in s or s[k] == 50:
        return None
    up = s[k] > 50
    n, cur, cut = 0, k, False
    while True:
        if cur not in s:
            cut = True
            break
        if (s[cur] > 50) != up or s[cur] == 50:
            break
        n += 1
        cur = prev_month(cur)
    start = prev_month(k, n - 1)
    last_same = None
    if not cut:                                   # 반대쪽 구간을 건너 그 전에 같은 쪽이던 마지막 달
        c = cur
        while c in s and ((s[c] > 50) != up or s[c] == 50):
            c = prev_month(c)
        last_same = c if c in s else None
    return up, n, start, cut, last_same


def move_streak(s, k):
    """k 달까지 같은 방향(오름/내림)으로 연속 움직인 개월 수"""
    n, cur, d = 0, k, None
    while cur in s and prev_month(cur) in s:
        ch = s[cur] - s[prev_month(cur)]
        if ch == 0:
            break
        up = ch > 0
        if d is None:
            d = up
        if up != d:
            break
        n += 1
        cur = prev_month(cur)
    return d, n


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    S = {c: load("ISMM_" + c) for c, _ in SUB}
    if not S["PMI"]:
        print("ISMM_PMI.csv 없음 — python reports/fetch_surveys.py ism 먼저")
        return 1
    k = sys.argv[1][:7] if len(sys.argv) > 1 else max(S["PMI"])
    if k not in S["PMI"]:
        print("%s 자료 없음 (최신 %s)" % (k, max(S["PMI"])))
        return 1
    p = prev_month(k)
    print("# ISM 제조업 필수 관점 — %s분 (전월 %s)" % (ym(k), ym(p)))

    print("\n## 1. 50 기준 연속 개월 · 방향 연속 (보도자료의 'N개월 연속 확장'과 맞는지 원문으로 대조할 것)")
    print("| 하위지수 | 값 | 전월차 | 50 기준 | 방향 연속 |")
    print("|---|---|---|---|---|")
    for c, nm in SUB:
        s = S[c]
        if k not in s:
            continue
        ch = (s[k] - s[p]) if p in s else None
        st = side_streak(s, k)
        if st is None:
            side = "50.0 (경계)"
        else:
            up, n, start, cut, last_same = st
            side = "%s %d개월 연속%s (%s~)" % ("50 위" if up else "50 아래", n, " 이상 — 자료 시작" if cut else "", start)
            if n <= 6 and last_same and not cut:
                side += " · 그 전 같은 쪽 마지막 = %s" % last_same
        d, n2 = move_streak(s, k)
        mv = "-" if d is None else "%d개월 연속 %s" % (n2, "상승" if d else "하락")
        print("| %s | %.1f | %s | %s | %s |" % (nm, s[k], "%+.1f" % ch if ch is not None else "-", side, mv))
    print("주의: 공급자 납기 50 위 = 납기가 느려짐, 고객 재고 50 아래 = '너무 적다', 가격 50 위 = 값이 오르는 중(수준이 내려도 50 위면 계속 오름).")
    print("하위지수 자료는 2022-02부터라 '자료 시작'이 붙은 연속 개월은 실제로 더 길 수 있다 — 그때는 보도자료 문구의 숫자를 쓴다.")

    print("\n## 2. 공급자 납기를 뺀 대체 지수 (신규주문·생산·고용·재고 평균) — '납기 지연이 끌어올린 PMI'를 걸러 본 활동 수준")
    alt = {}
    for m in S["PMI"]:
        if all(m in S[c] for c in EX_DELIV):
            alt[m] = sum(S[c][m] for c in EX_DELIV) / 4.0
    if k in alt:
        ytd = [alt[m] for m in sorted(alt) if m[:4] == k[:4] and m <= k]
        l12 = [alt[m] for m in sorted(alt) if prev_month(k, 11) <= m <= k]
        print("이번 달 %.1f (전월 %s) · PMI %.1f 과의 차이 %+.1f" % (alt[k], "%.1f" % alt[p] if p in alt else "-", S["PMI"][k], alt[k] - S["PMI"][k]))
        print("연초 이후 평균 %.1f (%d개월) → 이번 달이 평균보다 %+.1f · 최근 12개월 범위 %.1f~%.1f" % (sum(ytd) / len(ytd), len(ytd), alt[k] - sum(ytd) / len(ytd), min(l12), max(l12)))
        print("최근 6개월: " + " · ".join("%s %.1f" % (m[5:], alt[m]) for m in sorted(alt) if prev_month(k, 5) <= m <= k))

    print("\n## 3. 앞날 생산 신호 두 가지")
    print("| 월 | 신규주문 | 재고 | 생산 | 주문−재고 | 주문−생산 |")
    print("|---|---|---|---|---|---|")
    for i in range(5, -1, -1):
        m = prev_month(k, i)
        if all(m in S[c] for c in ("NEWORD", "INV", "PROD")):
            no, inv, pr = S["NEWORD"][m], S["INV"][m], S["PROD"][m]
            print("| %s | %.1f | %.1f | %.1f | %+.1f | %+.1f |" % (m, no, inv, pr, no - inv, no - pr))
    print("주문−재고: + 가 커질수록 앞으로 생산을 늘려야 하는 쪽. 주문−생산: +2 이상 = 일감 쌓임, −2 이하 = 일감 줄어듦(사이트 경제 상황 탭 ③의 위 띠와 같은 기준).")

    print("\n## 4. 고용지수 ↔ 같은 달 제조업 고용자 수(MANEMP 전월차, 천 명)")
    man = load("MANEMP")
    print("| 월 | ISM 고용 | 전월차 | 제조업 고용 전월차 |")
    print("|---|---|---|---|")
    for i in range(5, -1, -1):
        m = prev_month(k, i)
        if m not in S["EMP"]:
            continue
        e = S["EMP"][m]
        de = "%+.1f" % (e - S["EMP"][prev_month(m)]) if prev_month(m) in S["EMP"] else "-"
        dm = "%+.0f" % (man[m] - man[prev_month(m)]) if m in man and prev_month(m) in man else "미발표 (고용보고서 뒤에 채움)"
        print("| %s | %.1f | %s | %s |" % (m, e, de, dm))
    print("같은 달 고용보고서가 아직 안 나왔으면 '이번 주 고용보고서의 제조업 고용에서 확인'이라고 관전 포인트로 남긴다.")

    print("\n## 5. 원문에서 꼭 옮길 것 (.claude/src_cache/ism_%s.txt)" % k)
    print("- 가격·납기·고용 등 '올랐다/같다/내렸다' 응답 비율(특히 가격 % Higher) — 지수는 내려도 올랐다는 답이 얼마나 줄었는지")
    print("- Commodities Up in Price / Down in Price / in Short Supply 목록과 괄호 안 연속 개월 — 메모리·반도체·전자부품·철강·알루미늄·구리·연료는 빠짐없이")
    print("- ISM 이 직접 쓴 'N번째 연속 월' 문구(헤드라인·신규주문·납기)와 위 1번 표의 숫자가 맞는지")
    return 0


if __name__ == "__main__":
    sys.exit(main())
