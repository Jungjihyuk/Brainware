"""시험에 쓰는 가짜 볼트 · 사람 이름. 테스트는 이 상수만 쓴다 (코드에는 기본값이 없다).

시험 볼트는 테스트마다 임시 폴더에 만든다.
"""

NOTES = "Notes"  # 읽을 폴더
PROJECTS = "Projects"  # 읽을 폴더
PRIVATE = "Locked Room"  # 닫을 폴더 (출력에 우연히 나올 낱말은 피한다)
DIARY = "Secret Diary"  # 닫을 폴더
VAULT = "vault"  # 임시 볼트 폴더 이름
PERSON = "민수"  # 가짜 LanternSpec 프로젝트의 사람 작업자
PERSON_EN = "Minsu Kim"  # git 작성자 꼴의 사람 이름

ALLOW = (NOTES, PROJECTS)
DENY = (PRIVATE, DIARY)
TOML = f'allow = ["{NOTES}", "{PROJECTS}"]\ndeny = ["{PRIVATE}", "{DIARY}"]\n'
