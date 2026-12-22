'''사용자 점수·문항 점수와 단어 문항 선택 (F-34, docs/quiz/term_difficulty.md 4-3, 4-4, 5-1)

예상 정답 확률: P = 1 / (1 + 10^((문항 점수 - 사용자 점수) / 400))

점수 갱신 (Elo)
- 답안마다 사용자 점수 += K × (S - P), 문항 점수 -= 16 × (S - P). S는 정답 1, 오답·건너뛰기 0
  - 사용자 K: 첫 레슨 평가 이후 반영 답안이 20개 미만이면 40, 그 뒤 20
- 사용자가 그 문항을 처음 푼 단어 테스트·도전 답안만 반영 (다시 나온 문항, 도전 다시 풀기는 제외)
- 첫 레슨 평가를 마치기 전 답안은 사용자 점수와 문항 점수 모두 바꾸지 않음

초기 사용자 점수
- 처음 완료한 레슨의 문항별 첫 답안 중 정답 수로 설정. 체험 이관도 레슨 완료를 거치므로 같은 규칙
- 점수 기능 이전에 레슨을 마친 회원은 기본 점수 1000에서 갱신 시작 (initialized_at은 NULL)

문항 점수
- 반영한 답안이 없으면 용어 난이도 × 문항 난이도 초깃값을 매번 계산 (용어 난이도가 바뀌면 초깃값도 바뀜)
- 처음 반영할 때 learn_question_stats에 행 추가

- 커밋은 호출한 쪽에서
'''

import random
from datetime import datetime, timezone

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import (Glossary, LearnQuestion, LearnQuestionStats, UserChallengeAttempt, UserLessonProgress, UserSkill,
                        UserWordAnswer)

DEFAULT_RATING = 1000
LEVEL_RATING = {'하수': 800, '중수': 1000, '고수': 1200}  # 용어 난이도 하 기준
TERM_RATING = {'하': 0, '중': 100, '상': 200}  # 용어 난이도에 따라 더하는 점수
FIRST_LESSON_RATING = {5: 1150, 4: 1050, 3: 1000}  # 정답 수 → 초기 점수. 0~2개는 900
K_USER_EARLY, K_USER, EARLY_ANSWERS = 40, 20, 20
K_QUESTION = 16
TARGET, MARGIN = 0.75, 0.05  # 문항 선택의 목표 확률과 같게 보는 차이


def expected(user_rating: float, question_rating: float) -> float:
    '''예상 정답 확률'''
    return 1 / (1 + 10 ** ((question_rating - user_rating) / 400))


def user_rating(db: Session, user_id: int) -> float:
    return float(db.scalar(select(UserSkill.rating).where(UserSkill.user_id == user_id)) or DEFAULT_RATING)


def terms_of(q: LearnQuestion) -> list[str]:
    '''문항 점수 초깃값을 정하는 용어: 단어 문항은 연결 단어, 도전 문항은 선수 용어'''
    return [q.term] if q.purpose == 'word' else q.prereq_terms or []


def question_ratings(db: Session, questions: list[LearnQuestion]) -> dict[int, float]:
    '''문항 ID → 문항 점수 (한 번에 조회). 반영한 답안이 없으면 초깃값'''
    saved = dict(db.execute(select(LearnQuestionStats.question_id, LearnQuestionStats.rating)
                            .where(LearnQuestionStats.question_id.in_([q.question_id for q in questions]))).all())
    # 같은 용어는 분류가 달라도 용어 난이도가 같음 (load_raw.py glossary가 검사)
    difficulty = dict(db.execute(select(Glossary.term, Glossary.difficulty)
                                 .where(Glossary.term.in_({t for q in questions for t in terms_of(q)}),
                                        Glossary.difficulty.is_not(None))).all())

    def initial(q: LearnQuestion) -> int:
        steps = [TERM_RATING[difficulty[t]] for t in terms_of(q) if t in difficulty]
        return LEVEL_RATING[q.level or '고수'] + max(steps, default=TERM_RATING['중'])  # 난이도가 없는 문항은 도전 문항뿐

    return {q.question_id: float(saved[q.question_id]) if q.question_id in saved else initial(q) for q in questions}


def choose(questions: list[LearnQuestion], ratings: dict[int, float], rating: float, rng: random.Random) -> LearnQuestion:
    '''한 단어의 문항 중 예상 정답 확률이 목표에 가장 가까운 1개. 목표와의 거리 차이가 MARGIN 이내면 그중 무작위'''
    if not any(q.level == '중수' for q in questions):  # 하수 문항만 있는 단어는 선택을 조정하지 않음
        return rng.choice(questions)
    gap = {q.question_id: abs(expected(rating, ratings[q.question_id]) - TARGET) for q in questions}
    best = min(gap.values())
    return rng.choice([q for q in questions if gap[q.question_id] <= best + MARGIN])


def _locked(db: Session, model, key: str, value: int, **values):
    '''행이 없으면 추가한 뒤 잠가서 반환 (동시에 온 답안의 갱신이 서로 덮어쓰지 않도록)'''
    insert = pg_insert if db.get_bind().dialect.name == 'postgresql' else sqlite_insert
    db.execute(insert(model).values({key: value, **values}).on_conflict_do_nothing(index_elements=[key]))
    return db.scalar(select(model).where(getattr(model, key) == value).with_for_update()
                     .execution_options(populate_existing=True))


def _evaluated(db: Session, user_id: int) -> bool:
    '''첫 레슨 평가를 마쳤는지 (완료한 레슨이 있는지)'''
    return db.scalar(select(exists().where(UserLessonProgress.user_id == user_id,
                                           UserLessonProgress.completed_at.is_not(None))))


def apply_answer(db: Session, user_id: int, q: LearnQuestion, correct: bool) -> None:
    '''답안 1개를 두 점수에 반영. 첫 답안인지 기록으로 판단하므로 답안 기록을 추가하기 전에 호출'''
    if not _evaluated(db, user_id):
        return
    skill = _locked(db, UserSkill, 'user_id', user_id)
    record = UserWordAnswer if q.purpose == 'word' else UserChallengeAttempt
    if db.scalar(select(exists().where(record.user_id == user_id, record.question_id == q.question_id))):
        return
    stats = _locked(db, LearnQuestionStats, 'question_id', q.question_id,
                    rating=question_ratings(db, [q])[q.question_id])
    user, question = float(skill.rating), float(stats.rating)
    diff = correct - expected(user, question)  # True는 1, False는 0으로 계산
    skill.rating = round(user + (K_USER_EARLY if skill.n_answers < EARLY_ANSWERS else K_USER) * diff, 2)
    skill.n_answers += 1
    stats.rating = round(question - K_QUESTION * diff, 2)
    stats.n_answers += 1
    stats.n_correct += correct


def set_first_rating(db: Session, user_id: int, question_ids: list[int]) -> None:
    '''처음 완료하는 레슨이면 정답 수로 초기 점수 설정. 레슨 완료 시각을 기록하기 전에 호출'''
    if not question_ids or _evaluated(db, user_id):
        return
    # 날을 넘겨 다시 푼 문항은 첫 답안만 셈 (최근 답안부터 넣어 가장 이른 답안이 남음)
    first = dict(db.execute(select(UserWordAnswer.question_id, UserWordAnswer.result)
                            .where(UserWordAnswer.user_id == user_id, UserWordAnswer.question_id.in_(question_ids))
                            .order_by(UserWordAnswer.solved_on.desc())).all())
    skill = _locked(db, UserSkill, 'user_id', user_id)
    skill.rating = FIRST_LESSON_RATING.get(sum(r == 'correct' for r in first.values()), 900)
    skill.initialized_at = datetime.now(timezone.utc)
