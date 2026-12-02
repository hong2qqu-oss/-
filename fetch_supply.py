# -*- coding: utf-8 -*-
"""
코스피 수급 수집 → supply_data.json (현물=키움 / 파생=KRX)
- 현물(KOSPI): 키움 ka10051 '종합(KOSPI)' 금액. 키움 [0784]와 100% 일치.
- 파생(선물/옵션콜/옵션풋/주식선물): KRX MDCSTAT13101, 기관합계 기준. (pykrx 없이 순수 requests 로그인)
- 거래일 = 현물(키움)로 판정(휴장 stale 제거). 증분: 기존 json 보존, 누락분만.
- push: 로컬은 git, 서버(git 없음)는 GitHub Contents API(GITHUB_TOKEN).
키: 로컬 .env(서버) 또는 매매일지 .env(키움)+레지스트리(KRX). PC=git, 서버=GITHUB_TOKEN.
사용: python3 fetch_supply.py [--push] [--last N] [--redrv]
"""
import os, sys, json, time, base64, shutil, subprocess, re
import datetime as dt
import requests
from pathlib import Path
try:
    import winreg
except ImportError:
    winreg = None
try:  # 윈도우 콘솔(cp949)에서 '—' 같은 문자로 죽는 것 방지
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

OUT = Path(__file__).parent / "supply_data.json"
LOG = Path(__file__).parent / "supply_run.log"
JOURNAL_ENV = Path(r"C:\Users\user\OneDrive\바탕 화면\Trading\daily-trade-journal\.env")
KIWOOM = "https://api.kiwoom.com"
KRX_GET = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
# https 필수: JSESSIONID가 Secure라 http로는 쿠키가 실리지 않고, 게다가 평문 응답이
# 새 익명 세션을 내려보내 인증 쿠키를 덮어쓴다(=조회 전부 LOGOUT). 2026-09-17 증상.
GITHUB_REPO = "hong2qqu-oss/-"

DRV = {  # key -> (isuCd, isuOpt)
    "fut": ("KR___FUK2I", ""), "callopt": ("KR___OPK2I", "C"),
    "putopt": ("KR___OPK2I", "P"), "sfut": ("KR___FUEQU", ""),
}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

def log(m):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {m}"
    print(line)
    try: LOG.open("a", encoding="utf-8").write(line + "\n")
    except Exception: pass

def pnum(s):
    s = str(s).strip().replace(",", "").replace("+", "").replace("--", "-")
    try: return int(float(s))
    except: return 0

# ── 키 로드 ─────────────────────────────────────────────────
def _reg_env(name):
    if not winreg: return None
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment")
        v, _ = winreg.QueryValueEx(k, name); winreg.CloseKey(k); return v
    except Exception:
        return None

def _load_envfile(p, keys):
    if not p.exists(): return
    for ln in p.read_text(encoding="utf-8-sig").splitlines():
        ln = ln.lstrip("﻿").strip()
        if ln and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1); k = k.strip()
            if (keys is None or k in keys) and not os.environ.get(k):
                os.environ[k] = re.sub(r'\s+#.*$', '', v).strip()

def load_keys():
    _load_envfile(OUT.parent / ".env", None)           # 서버: 로컬 .env(전체)
    _load_envfile(JOURNAL_ENV, {"KIWOOM_APP_KEY", "KIWOOM_APP_SECRET"})  # PC: 키움
    for k in ("KRX_ID", "KRX_PW"):                      # PC: KRX는 레지스트리
        if not os.environ.get(k):
            v = _reg_env(k)
            if v: os.environ[k] = v

# ── 현물: 키움 ──────────────────────────────────────────────
def kiwoom_token():
    for k in ("KIWOOM_APP_KEY", "KIWOOM_APP_SECRET"):
        if not os.environ.get(k):
            raise SystemExit(f"키움 키 없음: {k} (매매일지 .env 확인)")
    try:
        r = requests.post(f"{KIWOOM}/oauth2/token", json={
            "grant_type": "client_credentials",
            "appkey": os.environ["KIWOOM_APP_KEY"], "secretkey": os.environ["KIWOOM_APP_SECRET"],
        }, headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=30)
    except Exception as e:
        raise SystemExit(f"키움 토큰 요청 실패: {type(e).__name__} {e}")
    t = r.json().get("token") if r.text.lstrip().startswith("{") else None
    if not t: raise SystemExit(f"키움 토큰 실패: HTTP {r.status_code} {r.text[:200]}")
    return t

def fetch_spot(tok, dd):
    r = requests.post(f"{KIWOOM}/api/dostk/sect", headers={
        "content-type": "application/json;charset=UTF-8", "authorization": f"Bearer {tok}",
        "api-id": "ka10051", "cont-yn": "N", "next-key": "",
    }, json={"mrkt_tp": "0", "amt_qty_tp": "0", "base_dt": dd, "dt": dd, "stex_tp": "3"}, timeout=20)
    for row in r.json().get("inds_netprps", []):
        if row.get("inds_nm") == "종합(KOSPI)":
            if pnum(row.get("trde_qty")) == 0: return None
            return {"ind": pnum(row["ind_netprps"]), "frn": pnum(row["frgnr_netprps"]), "inst": pnum(row["orgn_netprps"])}
    return None

# ── KRX 로그인 (순수 requests) ──────────────────────────────
def krx_login():
    s = requests.Session()
    s.get("https://data.krx.co.kr/contents/MDC/COMS/client/MDCCOMS001.cmd", headers={"User-Agent": UA}, timeout=15)
    s.get("https://data.krx.co.kr/contents/MDC/COMS/client/view/login.jsp?site=mdc",
          headers={"User-Agent": UA, "Referer": "https://data.krx.co.kr/contents/MDC/COMS/client/MDCCOMS001.cmd"}, timeout=15)
    payload = {"mbrNm": "", "telNo": "", "di": "", "certType": "",
               "mbrId": os.environ["KRX_ID"], "pw": os.environ["KRX_PW"]}
    hdr = {"User-Agent": UA, "Referer": "https://data.krx.co.kr/contents/MDC/COMS/client/MDCCOMS001.cmd"}
    url = "https://data.krx.co.kr/contents/MDC/COMS/client/MDCCOMS001D1.cmd"
    d = s.post(url, data=payload, headers=hdr, timeout=15).json()
    if d.get("_error_code") == "CD011":   # 중복로그인
        payload["skipDup"] = "Y"
        d = s.post(url, data=payload, headers=hdr, timeout=15).json()
    if d.get("_error_code") != "CD001":
        code, msg = d.get("_error_code"), d.get("_error_message")
        log(f"KRX 로그인 실패: {code} {msg}")
        if code == "CD010":   # 주기적 비밀번호 변경 강제 — 사람이 직접 바꿔야 풀린다
            log("  → KRX 사이트에서 비밀번호를 변경한 뒤 환경변수 KRX_PW 를 갱신하세요.")
        # 파생만 포기하고 현물은 계속 모은다 (여기서 죽으면 현물까지 멈춘다)
        return None
    log("KRX 로그인 완료")
    return s

KRX_HDR = {"User-Agent": UA, "X-Requested-With": "XMLHttpRequest",
           "Referer": "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd"}

_drv_err = set()   # 같은 사유를 매 요청마다 찍지 않기 위한 1회 기록

def fetch_drv(s, isuCd, isuOpt, dd):
    body = {"bld": "dbms/MDC/STAT/standard/MDCSTAT13101", "locale": "ko_KR", "prodId": "",
        "strtDd": dd, "endDd": dd, "inqTpCd": "1", "prtType": "AMT", "prtCheck": "SUN",
        "isuCd": isuCd, "isuOpt": isuOpt, "aggBasTpCd": "",
        "strtDdBox1": dd, "endDdBox1": dd, "share": "1", "money": "3", "csvxls_isNo": "false"}
    try:
        r = s.post(KRX_GET, data=body, headers=KRX_HDR, timeout=20)
    except Exception as e:
        if "net" not in _drv_err:
            _drv_err.add("net"); log(f"  KRX 요청 실패: {type(e).__name__} {e}"[:200])
        return None
    # KRX는 본문에 'LOGOUT'/'TEMPBLOCK' 등 평문 코드를 주고 JSON이 아니다 — 조용히 삼키지 말 것
    if r.status_code != 200 or not r.text.lstrip().startswith(("{", "[")):
        code = r.text.strip()[:40] or f"HTTP {r.status_code}"
        if code not in _drv_err:
            _drv_err.add(code)
            log(f"  KRX 조회 거부: {code} (HTTP {r.status_code}) — 파생 수집 불가")
        return None
    rows = r.json().get("output", [])
    d = {r["INVST_TP_NM"]: pnum(r.get("NETBID_TRDVAL")) for r in rows}
    if "합계" not in d: return None
    eok = lambda v: round(v / 1e8, 1)   # 억원 소수1자리
    return {"ind": eok(d.get("개인", 0)), "frn": eok(d.get("외국인", 0)), "inst": eok(d.get("기관합계", 0))}

# ── push (git or GitHub API) ────────────────────────────────
def github_api_push():
    tok = os.environ.get("GITHUB_TOKEN")
    if not tok: log("GITHUB_TOKEN 없음 — push 생략"); return
    api = f"https://api.github.com/repos/{GITHUB_REPO}/contents/supply_data.json"
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    sha = None
    g = requests.get(api, headers=h, params={"ref": "main"}, timeout=20)
    if g.status_code == 200: sha = g.json().get("sha")
    body = {"message": f"수급 자동갱신 {dt.date.today():%Y-%m-%d}",
            "content": base64.b64encode(OUT.read_bytes()).decode(), "branch": "main"}
    if sha: body["sha"] = sha
    r = requests.put(api, headers=h, json=body, timeout=30)
    log("GitHub API push " + ("완료" if r.status_code in (200, 201) else f"실패 {r.status_code} {r.text[:120]}"))

def push():
    if shutil.which("git") and (OUT.parent / ".git").exists():
        p = OUT.parent
        subprocess.run(["git", "add", "supply_data.json"], cwd=p)
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=p).returncode != 0:
            subprocess.run(["git", "commit", "-m", f"수급 자동갱신 {dt.date.today():%Y-%m-%d}"], cwd=p)
        else:
            log("변경 없음 — 커밋 생략")
        # 다른 작업(FRED 미러 등)이 원격을 앞서가면 non-fast-forward로 push가 거부되므로
        # 항상 rebase로 먼저 맞추고 push. 미푸시 커밋이 쌓여 있어도 여기서 같이 올라감.
        def git(*a):
            r = subprocess.run(["git", *a], cwd=p, capture_output=True, text=True, encoding="utf-8", errors="replace")
            return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
        rc, out, err = git("pull", "--rebase", "--autostash", "origin", "main")
        if rc != 0:
            git("rebase", "--abort")
            log("git pull --rebase 실패: " + (err or out)[-200:])
            return
        if git("log", "origin/main..main", "--oneline")[1]:
            rc, out, err = git("push", "origin", "main")
            log("git push " + ("완료" if rc == 0 else "실패: " + err[-200:]))
        else:
            log("원격과 동일 — push 생략")
    else:
        github_api_push()

# ── 거래일/메인 ─────────────────────────────────────────────
def drv_incomplete(v):
    # 파생 4종 중 하나라도 미수집(None)이거나 3주체 전부 0(장중/미발표 sentinel)이면 재수집 대상.
    # → 저녁 발표 전 장중에 긁혀 0으로 박힌 날(특히 주식선물)이 다음 실행에서 자동 보정됨.
    for k in DRV:
        x = v.get(k)
        if x is None:
            return True
        if x.get("ind", 0) == 0 and x.get("frn", 0) == 0 and x.get("inst", 0) == 0:
            return True
    return False

def existing_map():
    if OUT.exists():
        j = json.loads(OUT.read_text(encoding="utf-8"))
        return {d["date"]: d["v"] for d in j.get("days", [])}
    return {}

def candidate_dates(lookback=230):
    today = dt.date.today(); out, d = [], today
    for _ in range(lookback):
        if d.weekday() < 5: out.append(d.strftime("%Y-%m-%d"))
        d -= dt.timedelta(days=1)
    return sorted(out)

def main():
    log("===== 시작 =====")
    last = int(sys.argv[sys.argv.index("--last")+1]) if "--last" in sys.argv else None
    load_keys()
    ktok = kiwoom_token()
    ks = krx_login()
    data = existing_map()
    cands = candidate_dates()
    if last: cands = cands[-last:]
    today = dt.date.today().strftime("%Y-%m-%d")

    new_spot = [d for d in cands if d not in data]
    if today not in new_spot and dt.date.today().weekday() < 5: new_spot.append(today)
    log(f"현물 수집 {len(new_spot)}일")
    for d in new_spot:
        sp = fetch_spot(ktok, d.replace("-", ""))
        if sp is None: continue
        if d in data: data[d]["spot"] = sp
        else: data[d] = {"spot": sp, "fut": None, "callopt": None, "putopt": None, "sfut": None}
        time.sleep(0.2)

    ordered, prev = [], None
    for d in sorted(data):
        sp = data[d].get("spot")
        if sp and sp == prev: continue
        ordered.append(d); prev = sp

    redrv = "--redrv" in sys.argv
    todo = [] if ks is None else [d for d in ordered if redrv or drv_incomplete(data[d]) or d == today]
    if ks is None:
        log("파생 수집 건너뜀 (KRX 로그인 실패) — 기존 파생값은 그대로 보존")
    else:
        log(f"파생 수집 {len(todo)}일")
    for i, d in enumerate(todo):
        dd = d.replace("-", "")
        for key, (isu, opt) in DRV.items():
            data[d][key] = fetch_drv(ks, isu, opt, dd)
            time.sleep(0.12)
        if (i+1) % 30 == 0: log(f"  ...{i+1}/{len(todo)}")

    days = [{"date": d, "v": data[d]} for d in ordered]
    # days가 기존 파일과 동일하면 쓰지 않는다 (updated 타임스탬프만 바뀌어 빈 커밋 쌓이는 것 방지)
    old_days = json.loads(OUT.read_text(encoding="utf-8")).get("days") if OUT.exists() else None
    if old_days == days:
        log(f"데이터 변경 없음 — 저장 생략 (총 {len(days)}일)")
    else:
        payload = {"updated": dt.datetime.now().isoformat(timespec="seconds"), "unit": "억원",
                   "source": "현물=키움[0784] ka10051 / 파생=KRX MDCSTAT13101", "days": days}
        OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        log(f"저장 총 {len(days)}일")
    if "--push" in sys.argv: push()
    log("===== 끝 =====")

if __name__ == "__main__":
    # 어떤 이유로 죽든 로그에 사유를 남긴다. 예전엔 main() 앞부분(키 로드·키움 토큰)에서
    # 죽으면 supply_run.log 에 "===== 시작 ====="만 남아 원인 추적이 불가능했다.
    try:
        main()
    except SystemExit as e:
        if e.code not in (0, None):
            log(f"중단: {e.code}")
            log("===== 끝(실패) =====")
        raise
    except BaseException as e:
        import traceback
        log(f"예외: {type(e).__name__} {e}"[:300])
        log("  " + " | ".join(traceback.format_exc().strip().splitlines())[-400:])
        log("===== 끝(실패) =====")
        raise
