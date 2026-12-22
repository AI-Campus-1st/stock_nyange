'''관리자 웹 사용자 통계·이탈 분석·매출 계산 테스트 (가상 데이터, DB 없음)'''
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'admin'))

from admin_core import analytics as an  # noqa: E402

TODAY = date(2026, 12, 1)  # 화요일


def d(n):
    '''오늘에서 n일 전'''
    return TODAY - timedelta(days=n)


def test_active_series_windows():
    activity = [(1, d(0)), (2, d(0)), (3, d(3)), (4, d(10)), (1, d(29)), (5, d(30))]
    row = an.active_series(activity, TODAY, TODAY)[0]
    assert (row['dau'], row['wau'], row['mau']) == (2, 3, 4)  # 5번은 30일 전이라 MAU 밖
    assert row['stickiness'] == 0.5


def test_lifetimes_and_churn():
    users = [{'user_id': 1, 'created_on': d(60)}, {'user_id': 2, 'created_on': d(40)}, {'user_id': 3, 'created_on': d(5)}]
    activity = [(1, d(60)), (1, d(1)), (2, d(40)), (2, d(38)), (3, d(5))]
    rows = {r['user_id']: r for r in an.lifetimes(users, activity, TODAY)}
    assert rows[1]['churned'] is False and rows[1]['span_days'] == 60
    assert rows[2]['churned'] is True and rows[2]['span_days'] == 3 and rows[2]['days_since_last'] == 38
    assert rows[3]['churned'] is False  # 가입 14일 미만은 이탈 판단 안 함
    buckets, summary = an.lifetime_summary(list(rows.values()))
    assert summary['churned'] == 1 and summary['median_span_churned'] == 3
    assert next(b for b in buckets if b['구간'] == '2~7일')['이탈'] == 1


def test_cohort_retention_marks_future_weeks_none():
    users = [{'user_id': 1, 'created_on': d(14)}, {'user_id': 2, 'created_on': d(14)}]
    activity = [(1, d(14)), (2, d(14)), (1, d(7))]
    row = an.cohort_retention(users, activity, TODAY, weeks=4)[0]
    assert row['가입자'] == 2 and row['0주차'] == 1.0 and row['1주차'] == 0.5
    assert row['3주차'] is None


def test_churn_flags_and_stop_point():
    life = [{'user_id': 7, 'span_days': 2, 'churned': True, 'nickname': 'a'},
            {'user_id': 8, 'span_days': 40, 'churned': True, 'nickname': 'b'},
            {'user_id': 9, 'span_days': 50, 'churned': False, 'nickname': 'c'}]
    lessons = {7: [{'chapter_no': 1, 'seq': 1, 'learned_on': d(30), 'completed_at': None}],
               8: [{'chapter_no': 1, 'seq': s, 'learned_on': d(60 - s), 'completed_at': datetime(2026, 10, 1, tzinfo=timezone.utc)}
                   for s in range(1, 4)]}
    words = {8: {'correct': 3, 'wrong': 9, 'retry': 12}}
    flag_rows, stop_rows, detail = an.churn_analysis(life, lessons, words, {})
    by_user = {x['user_id']: x for x in detail}
    assert set(by_user) == {7, 8}
    assert set(by_user[7]['flags']) == {'no_lesson', 'short_use', 'stopped_mid_lesson'}
    assert set(by_user[8]['flags']) == {'low_accuracy', 'retry_pile'}
    assert by_user[8]['stop'] == (1, 3)
    assert {r['멈춘 지점']: r['회원 수'] for r in stop_rows} == {'완료 레슨 없음': 1, '1장 3번째 레슨': 1}
    assert next(r for r in flag_rows if r['이탈 직전 행동'] == an.CHURN_FLAGS['no_lesson'])['이탈 회원 중 비율'] == 0.5


def test_survey_summary():
    surveys = [{'reasons': ['too_hard', 'no_time'], 'member_days': 3}, {'reasons': ['too_hard'], 'member_days': 45},
               {'reasons': [], 'member_days': 0}]
    rows, buckets = an.survey_summary(surveys)
    assert rows[0] == {'사유': '내용이 어려워요', '응답 수': 2, '응답자 중 비율': 0.67}
    assert {b['이용 기간'] for b in buckets} == {'1일', '2~7일', '31~90일'}


def test_revenue_summary():
    orders = [{'user_id': 1, 'package_id': 'coins_550', 'amount_krw': 5000, 'paid_on': d(2)},
              {'user_id': 1, 'package_id': 'coins_100', 'amount_krw': 1000, 'paid_on': d(1)},
              {'user_id': 2, 'package_id': 'coins_550', 'amount_krw': 5000, 'paid_on': d(1)},
              {'user_id': 3, 'package_id': 'coins_1200', 'amount_krw': 10000, 'paid_on': d(40)}]
    r = an.revenue_summary(orders, total_users=10, start=d(6), end=TODAY, signup_by_user={1: d(10), 2: d(1)})
    assert (r['total'], r['orders'], r['payers'], r['arppu'], r['payer_rate']) == (11000, 3, 2, 5500, 0.2)
    assert r['by_package'][0] == {'상품': 'coins_550', '건수': 2, '매출': 10000}
    assert r['median_days_to_first_purchase'] == 4  # 1번 8일, 2번 0일
    assert sum(x['매출'] for x in r['daily']) == 11000 and len(r['daily']) == 7


def test_refresh_state():
    now = datetime(2026, 12, 5, tzinfo=timezone.utc)
    assert an.refresh_state('daily', 'success', now - timedelta(hours=20), now) == '정상'
    assert an.refresh_state('daily', 'failed', now - timedelta(hours=20), now) == '최근 실행 실패'
    assert an.refresh_state('daily', 'failed', now - timedelta(hours=40), now) == '갱신 지연'
    assert an.refresh_state('daily', 'running', None, now) == '갱신 지연'
    assert an.refresh_state('weekly', 'success', now - timedelta(days=6), now) == '정상'
    assert an.refresh_state('local', 'success', now - timedelta(days=30), now) == '수동 실행'


def test_stop_point_follows_mixed_order():
    '''1·2장은 이어진 순번으로 섞여 있어 순번이 큰 레슨이 멈춘 지점. 3장은 순번이 1이어도 가장 뒤'''
    done = [{'chapter_no': c, 'seq': s, 'learned_on': date(2026, 12, 1), 'completed_at': 1} for c, s in ((1, 1), (2, 2), (1, 3))]
    life = {'span_days': 5}
    assert an.churn_flags(life, done, {}, {})[1] == (1, 3)
    done.append({'chapter_no': 3, 'seq': 1, 'learned_on': date(2026, 12, 1), 'completed_at': 1})
    assert an.churn_flags(life, done, {}, {})[1] == (3, 1)
