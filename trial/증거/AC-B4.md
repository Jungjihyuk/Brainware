# AC-B4 판정표 — LangGraph 주변 강한 연결 30개

상태: 🧑 사람이 판정할 차례 (표는 2026-11-25 바퀴 10에서 루프가 만듦, 커밋 `28bd02a`의 연결 규칙)

## 하는 법
1. 각 줄의 두 개념이 **실제로 서로 관련 있는지** 내 기준으로 본다 (근거 글은 참고만)
2. "판정" 칸에 ✅(맞음) 또는 ❌(아님), 필요하면 메모
3. ✅가 **24개 이상(8할)** 이면 통과. 모자라면 루프가 메모를 보고 규칙을 고친 뒤 표를 다시 만든다

뽑은 방법: 본문 · 경로 · 태그에 `langgraph`가 있는 노트의 개념이 한쪽 이상 낀 강한 연결(근거 2가지 이상)을, 양쪽 다 LangGraph인 것 → 근거 가짓수 → 근거 수 순으로 30개.

LangGraph 노트 66개 · 그 개념이 낀 강한 연결 32개 (양쪽 다 LangGraph 8) · 아래 30개

| # | 개념 A | 개념 B | 근거 | 판정 (✅ 맞음 / ❌ 아님) | 메모 |
|---|---|---|---|---|---|
| 1 | 01-LangGraph 개요 및 아키텍처 | 📌 00-LangGraph-MOC | 🔗 직접 링크 2개: 「📌 00-LangGraph-MOC」에서 [[01-LangGraph 개요 및 아키텍처]] · 「01-LangGraph 개요 및 아키텍처」에서 [[📌 00-LangGraph-MOC]] <br> 🗂 같은 묶음 3개: 태그 #study/ai · 태그 #study/langgraph · 태그 #ai/agent <br> 👻 드문 말이 겹침: dag, 루프와, human-in-the-loop, persistence |  |  |
| 2 | 01-LangGraph 개요 및 아키텍처 | 📌 00-Langchain-MOC | 🔗 직접 링크: 「01-LangGraph 개요 및 아키텍처」에서 [[📌 00-Langchain-MOC]] <br> 🗂 같은 묶음: MOC「📌 00-LangGraph-MOC」 <br> 👻 드문 말이 겹침: 분기와, runnable, 구성요소 |  |  |
| 3 | 01-Deep-Research-발전사-Overview | 📌 00-Deep-Research-MOC | 🔗 직접 링크: 「📌 00-Deep-Research-MOC」에서 [[01-Deep-Research-발전사-Overview]] <br> 👻 드문 말이 겹침: exam, humanity, smolagents, synthesis, 브라우징 외 9개 |  |  |
| 4 | 01-Langchain 개요 | 01-langchain 기본 사용법 | 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 <br> 👻 드문 말이 겹침: 전환기, chains, messages, parsers, 써드파티 외 4개 |  |  |
| 5 | 01-Langchain 개요 | 📌 00-LangGraph-MOC | 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 <br> 👻 드문 말이 겹침: production, stateful, human-in-the-loop, persistence |  |  |
| 6 | 01-Langchain 개요 | 📌 00-Langchain-MOC | 🔗 직접 링크: 「📌 00-Langchain-MOC」에서 [[01-Langchain 개요]] <br> 👻 드문 말이 겹침: langserve, tracing, runnable, langsmith |  |  |
| 7 | 01-langchain 기본 사용법 | 📌 00-Langchain-MOC | 🔗 직접 링크: 「📌 00-Langchain-MOC」에서 [[01-langchain 기본 사용법]] <br> 👻 드문 말이 겹침: chatopenai, langchain-community, invoke |  |  |
| 8 | AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 | AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 흐름도.excalidraw | 🔗 직접 링크: 「AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지」에서 [[AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 흐름도.excalidraw]] <br> 👻 드문 말이 겹침: darwin, 경계만, 고쳐지는, 고칠까, 길어진 외 40개 |  |  |
| 9 | ReAct (Reasoning + Acting) | Tool Calling 지원 모델과 미지원 모델의 차이점 | 🔗 직접 링크: 「ReAct (Reasoning + Acting)」에서 [[Tool Calling 지원 모델과 미지원 모델의 차이점]] <br> 🗂 같은 묶음 3개: 태그 #LLM · 태그 #AI-Engineering · 태그 #Agent <br> 👻 드문 말이 겹침: premature, trajectory, 의존하여, 파서를, 프롬프트에 외 6개 |  |  |
| 10 | Prompt-Context 도구 호출과 Native Tools 방식의 기술적 차이 | ReAct (Reasoning + Acting) | 🔗 직접 링크: 「Prompt-Context 도구 호출과 Native Tools 방식의 기술적 차이」에서 [[ReAct (Reasoning + Acting)]] <br> 🗂 같은 묶음 2개: 태그 #LLM · 태그 #AI-Engineering <br> 👻 드문 말이 겹침: 주입된다, 구현패턴, 프롬프트에, 정규식, 호출을 |  |  |
| 11 | 01-LangGraph 개요 및 아키텍처 | Loop Engineering | 🔗 직접 링크: 「01-LangGraph 개요 및 아키텍처」에서 [[Loop Engineering]] <br> 🗂 같은 묶음: MOC「📌 00-LangGraph-MOC」 <br> 👻 드문 말이 겹침: dag, 승인을, 루프가, 루프를 |  |  |
| 12 | AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 | 🎼 AI Agent Orchestration MOC | 🔗 직접 링크 2개: 「AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지」에서 [[🎼 AI Agent Orchestration MOC]] · 「🎼 AI Agent Orchestration MOC」에서 [[AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지]] <br> 👻 드문 말이 겹침: self-improving, 실행과, 하네스를 |  |  |
| 13 | 01-Langchain 개요 | 03-Chain-LCEL | 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 <br> 👻 드문 말이 겹침: 조합하기, runnable, langsmith |  |  |
| 14 | 01-Langchain 개요 | 04-RAG-구축 | 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 <br> 👻 드문 말이 겹침: retriever, langsmith, retrieval |  |  |
| 15 | 01-Langchain 개요 | invoke-동작원리 | 🔗 직접 링크: 「invoke-동작원리」에서 [[01-Langchain 개요]] <br> 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 |  |  |
| 16 | 01-langchain 기본 사용법 | 03-Chain-LCEL | 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 <br> 👻 드문 말이 겹침: 파이프라인으로, 구성하기, async, invoke, stream 외 3개 |  |  |
| 17 | 01-langchain 기본 사용법 | 04-RAG-구축 | 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 <br> 👻 드문 말이 겹침: chroma, faiss, huggingface, vector |  |  |
| 18 | 01-langchain 기본 사용법 | invoke-동작원리 | 🗂 같은 묶음: MOC「📌 00-Langchain-MOC」 <br> 👻 드문 말이 겹침: batch, invoke, 호출할 |  |  |
| 19 | 01-langchain 기본 사용법 | 복습 취약점 로그 | 🔗 직접 링크: 「복습 취약점 로그」에서 [[01-langchain 기본 사용법]] <br> 👻 드문 말이 겹침: create_agent, batch, invoke, stream |  |  |
| 20 | 03-Chain-LCEL | 📌 00-Langchain-MOC | 🔗 직접 링크: 「📌 00-Langchain-MOC」에서 [[03-Chain-LCEL]] <br> 👻 드문 말이 겹침: invoke, runnable, langsmith |  |  |
| 21 | AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 | Loop Engineering | 🔗 직접 링크: 「AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지」에서 [[Loop Engineering]] <br> 👻 드문 말이 겹침: verifier, 반복해, 수렴시킬까, 엮을까, 지시할까 외 12개 |  |  |
| 22 | AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 | 나의 하네스 — 구조와 운영 방식 | 🔗 직접 링크: 「나의 하네스 — 구조와 운영 방식」에서 [[AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지]] <br> 👻 드문 말이 겹침: 맹점을, 하네스를, 루프를 |  |  |
| 23 | AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 | 에이전트 코딩 도구 지형 - 하네스에서 검증·거버넌스까지 | 🔗 직접 링크: 「에이전트 코딩 도구 지형 - 하네스에서 검증·거버넌스까지」에서 [[AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지]] <br> 👻 드문 말이 겹침: 나왔나, 오케스트레이션의, 보여줄까, handoff, 검사하고 외 6개 |  |  |
| 24 | AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지 | 📌 00-Prompt-Engineering-MOC | 🔗 직접 링크: 「AI 엔지니어링 패러다임의 진화 - Prompt에서 Self-Improving Agent까지」에서 [[📌 00-Prompt-Engineering-MOC]] <br> 👻 드문 말이 겹침: chain-of-thought, 지시문, few-shot |  |  |
| 25 | AST (추상 구문 트리) | ReAct (Reasoning + Acting) | 🗂 같은 묶음: 태그 #LLM <br> 👻 드문 말이 겹침: 사소한, hallucination, 오류가 |  |  |
| 26 | GBNF 문법 | ReAct (Reasoning + Acting) | 🗂 같은 묶음: 태그 #LLM <br> 👻 드문 말이 겹침: 못하므로, 프롬프트에, 정규식 |  |  |
| 27 | LLM API Cache hit 조건 | ReAct (Reasoning + Acting) | 🗂 같은 묶음: 태그 #LLM <br> 👻 드문 말이 겹침: 멀티턴, 발생하는가, 줄바꿈 |  |  |
| 28 | Loop Engineering | ReAct (Reasoning + Acting) | 🔗 직접 링크: 「ReAct (Reasoning + Acting)」에서 [[Loop Engineering]] <br> 👻 드문 말이 겹침: 잡음이, observation, 루프가, 피드백을, 환경과 |  |  |
| 29 | ReAct (Reasoning + Acting) | 서빙 스택 비교 — llama.cpp vs ollama vs vLLM vs TensorRT-LLM | 🗂 같은 묶음: 태그 #LLM <br> 👻 드문 말이 겹침: 목적을, 보고서를, static |  |  |
| 30 | ReAct (Reasoning + Acting) | 📌 00-LLM-MOC | 🔗 직접 링크: 「ReAct (Reasoning + Acting)」에서 [[📌 00-LLM-MOC]] <br> 👻 드문 말이 겹침: acting, 프롬프팅, cot, 구현패턴, prompting 외 1개 |  |  |

## 결과 (사람이 채움)
- ✅ __ / 30 → 통과 · 실패
