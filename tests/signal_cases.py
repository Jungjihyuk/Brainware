"""고정 질문 묶음: 상황마다 걸려야 할 문장과 걸리면 안 되는 문장.

한 줄 = (입력, 기대한 규칙 번호 또는 "" , 물을지, 기대한 개념 이름들).
놓친 문장이 나오면 여기에 더해, 다음부터는 판정이 그 문장을 반드시 잡게 한다.
"""

from __future__ import annotations

VAULT = {"moe": "MoE", "kv 캐시": "KV 캐시", "양자화": "양자화", "postmessage": "postMessage"}
ANSWER_TERMS = ("postMessage", "iframe")
CODE_NAMES = frozenset({"pace_rules", "signals.py", "dashboard"})

Case = tuple[str, str, bool, tuple[str, ...]]

CASES: list[Case] = [
    # A1 개념 질문
    ("MCP Apps는 무슨 기술이 활용되는거야?", "A1", True, ("MCP Apps",)),
    ("근데 KV 캐시가 뭐야", "A1", True, ("KV 캐시",)),
    ("MCP Apps 설명해 줘", "A1", True, ("MCP Apps",)),
    ("양자화는 어떻게 동작해?", "A1", True, ("양자화",)),
    ("What is a vector clock?", "A1", True, ("What is a vector clock",)),
    ("트랜잭션 격리 수준이 뭐야", "A1", True, ("트랜잭션 격리 수준",)),
    # A2 스스로 모른다고 함
    ("양자화 잘 모르겠어", "A2", True, ("양자화",)),
    ("이 부분 헷갈려", "A2", True, ("postMessage",)),
    ("CRDT는 처음 들어봐", "A2", True, ("CRDT",)),
    # A3 방금 들은 말을 되물음
    ("그게 무슨 말이야?", "A3", True, ("postMessage",)),
    ("쉽게 말해 줘", "A3", True, ("postMessage",)),
    ("iframe 샌드박스를 풀어서 설명해 줘", "A3", True, ("iframe 샌드박스",)),
    # A4 차이
    ("MoE랑 Dense 모델 차이가 뭐야", "A4", True, ("MoE", "Dense 모델")),
    ("REST와 GraphQL 차이", "A4", True, ("REST", "GraphQL")),
    # A5 맞는지 확인
    ("MoE는 전문가 여러 개를 고르는 거라는 거 맞지?", "A5", True, ("MoE",)),
    ("KV 캐시는 앞 토큰 계산을 저장하는 거 맞아?", "A5", True, ("KV 캐시",)),
    # B1 오류를 붙여 묻기
    ("Traceback (most recent call last): KeyError: 'x' 이거 왜 이래", "B1", True, ("KeyError",)),
    ("npm ERR! error: ERESOLVE 이거 어떻게 고쳐?", "B1", True, ("ERESOLVE",)),
    # 묻지 않음 — 작업 지시
    ("테스트 돌려 줘", "", False, ()),
    ("커밋해 줘", "", False, ()),
    ("README 고쳐 줘", "", False, ()),
    # 묻지 않음 — 저장소 안 이름
    ("pace_rules 뭐야", "A1", False, ()),
    ("src/brainware/status/signals.py 어디 있어? 뭐야", "A1", False, ()),
    ("dashboard 함수가 뭐야", "A1", False, ()),
    # 묻지 않음 — 신호 없음
    ("오늘 날씨 좋다", "", False, ()),
    ("좋아 그렇게 하자", "", False, ()),
]
