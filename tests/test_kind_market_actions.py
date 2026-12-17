'''KIND 관리종목 현재 목록 엑셀 응답 파싱 테스트 (네트워크 없이 응답 HTML 일부로 확인)'''
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline' / 'collect'))
import kind_market_actions as kma  # noqa: E402

SAMPLE = '''
<table class="bbs_tb" border=1>
  <tr><th>종목명</th><th>종목코드</th><th>지정일</th><th>지정사유</th></tr>
    <tr>
      <td class="first">다이나맥</td>
      <td style='mso-number-format: "@";text-align:center;'>000040</td>
      <td style="text-align:center;">2026-09-07</td>
      <td>시가총액 미달</td>
    </tr>
    <tr>
      <td class="first">S&amp;T예시</td>
      <td style='mso-number-format: "@";text-align:center;'>00104K</td>
      <td style="text-align:center;">2026-11-23</td>
      <td>주가 미달(동전주),시가총액 미달</td>
    </tr>
</table>
'''


def test_parse_rows():
    rows = kma.parse_rows(SAMPLE, 'KOSPI', '2026-12-09')
    assert [r['stock_code'] for r in rows] == ['000040', '00104K']
    assert rows[1]['corp_name'] == 'S&T예시'  # HTML 엔티티 복원
    assert rows[1]['reason_raw'] == '주가 미달(동전주),시가총액 미달'
    assert all(r['action_type'] == 'managed' and r['market'] == 'KOSPI' for r in rows)
    assert list(rows[0]) == kma.COLUMNS


def test_header_row_not_parsed():
    assert kma.parse_rows('<tr><th>종목명</th><th>종목코드</th></tr>', 'KOSDAQ', '2026-12-09') == []
