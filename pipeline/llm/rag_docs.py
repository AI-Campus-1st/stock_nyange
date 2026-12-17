'''RAG 자료 만들기: DB 행 → 검색 문서(청크 목록) (DB·API 없이 계산하는 순수 함수)

- 문서 종류와 public_docs 저장값
  | 종류 | source_type | source_key | 청크 |
  | 용어 사전 | lesson | glossary:<용어>:<분류> | 1개 |
  | 학습 문항 | lesson | question:<문항 ID> | 1개 (지문·보기·정답·해설) |
  | 공시 본문 | disclosure | 접수번호 14자리 | 본문 길이에 따라 여러 개 |
  | 공시 항목 표 | disclosure | <접수번호>:table | 1~2개 (번호 항목 표만 모음) |
  | 보도자료 | press | <출처>:<게시물 키> | 본문 길이에 따라 여러 개 |
- 긴 본문 청킹: 줄 단위로 모아 CHUNK_CHARS 이하로 자르고, 앞 청크의 끝 OVERLAP_CHARS를 다음 청크 앞에 겹쳐 붙임.
  모든 청크 맨 앞에 제목 줄을 붙여, 청크만 따로 검색돼도 어느 문서인지 알 수 있게 함
- 청킹 기준값은 1차 값이며 품질 비교(experiments.md) 후 확정
'''

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from datetime import date

CHUNK_CHARS = 900
OVERLAP_CHARS = 150
MAX_CHUNKS_PER_DOC = 40   # 아주 긴 공시(정기보고서 등)의 임베딩 비용 상한
TABLE_LINE_CHARS = 120   # 항목 표에 넣는 줄 최대 길이 (긴 정관·약정 문구는 제외)
MIN_TABLE_LINES = 3      # 번호 항목 줄이 이보다 적으면 항목 표 문서를 만들지 않음
ATTACHMENT_SOURCES = {'krx'}  # 첨부 추출 텍스트를 RAG 문서에 넣는 보도자료 출처

CHAPTER_BY_CATEGORY = {'주식·시장': 1, '금융·경제': 2, '기업·공시': 3}
LEARNING_PUBLISHER = '스톡냥이 학습 자료'
DART_URL = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={}'


@dataclass
class RagDoc:
    kind: str                 # glossary / question / disclosure / press (metadata.kind)
    source_type: str          # lesson / disclosure / press
    source_key: str
    title: str
    url: str
    published_at: date
    chunks: list[str]
    chapter_no: int | None = None
    corp_code: str | None = None
    publisher: str | None = None
    metadata: dict = field(default_factory=dict)

    def content_hash(self, embed_model: str) -> str:
        '''내용·제목·임베딩 모델이 같으면 같은 값 → 다시 적재할 때 바뀐 문서만 임베딩'''
        raw = json.dumps([embed_model, self.title, self.url, self.chunks], ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()


def chunk_text(text: str, header: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS,
               max_chunks: int = MAX_CHUNKS_PER_DOC) -> list[str]:
    '''본문을 줄 단위로 묶어 청크로 나눔. 한 줄이 size보다 길면 글자 수로 자름'''
    body_size = size - len(header) - 1
    if body_size < 100:
        raise ValueError('제목이 너무 길어 청크 본문 공간이 부족함')
    lines = []
    for line in (ln.strip() for ln in text.splitlines()):
        while len(line) > body_size:
            lines.append(line[:body_size])
            line = line[body_size:]
        if line:
            lines.append(line)
    chunks, current = [], ''
    for line in lines:
        if current and len(current) + 1 + len(line) > body_size:
            chunks.append(current)
            tail = current[-overlap:] if overlap else ''
            current = tail if len(tail) + 1 + len(line) <= body_size else ''
        current = f'{current}\n{line}' if current else line
        if len(chunks) >= max_chunks:
            break
    if current and len(chunks) < max_chunks:
        chunks.append(current)
    return [f'{header}\n{c}' for c in chunks]


def glossary_doc(row: dict, today: date) -> RagDoc:
    term, category = row['term'], row['category']
    english = f' ({row["english"]})' if row.get('english') else ''
    lines = [f'[용어 사전] {term}{english}', f'분류: {category}' + (f' > {row["subcategory"]}' if row.get('subcategory') else ''),
             f'풀이: {row["explanation"]}']
    if row.get('source_hint'):
        lines.append(f'주로 나오는 자료: {row["source_hint"]}')
    updated = row.get('updated_at')
    return RagDoc(kind='glossary', source_type='lesson', source_key=f'glossary:{term}:{category}', title=f'용어 사전: {term}',
                  url=f'/glossary/{term}', published_at=updated.date() if updated else today, chunks=['\n'.join(lines)],
                  chapter_no=CHAPTER_BY_CATEGORY.get(category), publisher=LEARNING_PUBLISHER,
                  metadata={'term': term, 'category': category})


def _choice_text(choice) -> str:
    if isinstance(choice, dict):
        return str(choice.get('text') or choice.get('label') or json.dumps(choice, ensure_ascii=False))
    return str(choice)


def question_doc(row: dict, today: date) -> RagDoc:
    '''검수 완료 문항 (문제·보기·정답·해설·지문). 문제 풀이 중에는 챗봇이 잠기므로 정답까지 적재
    - 정답이 보기 번호면 보기 글을 함께 씀 ("정답: 1번 (…)")
    - 심화 문제는 세트 지문(passage, set_title)을 맨 뒤에 붙임. 청크가 나뉘어도 첫 청크에 문제·정답·해설이 남게 함'''
    # 한 세트에 문항이 여러 개라 세트 안 순번을 붙여 출처 카드 제목을 구분
    set_label = f'{row["set_title"]} {row["set_seq"]}번' if row.get('set_title') and row.get('set_seq') else row.get('set_title')
    label = row.get('term') or set_label or row['qtype']
    choices = [_choice_text(c) for c in row.get('choices') or []]
    lines = [f'[학습 문항] {row["chapter_no"]}장 · {label}', f'문제: {row["prompt"]}']
    lines += [f'보기 {i}: {c}' for i, c in enumerate(choices, start=1)]
    answer = str(row['answer']).strip()
    if answer.isdigit() and 1 <= int(answer) <= len(choices):
        answer = f'{answer}번 ({choices[int(answer) - 1]})'
    lines += [f'정답: {answer}', f'해설: {row["explanation"]}']
    if row.get('passage'):
        lines.append(f'지문: {row["passage"]}')
    reviewed = row.get('reviewed_at')
    return RagDoc(kind='question', source_type='lesson', source_key=f'question:{row["question_id"]}',
                  title=f'학습 문항: {label}', url=f'/questions/{row["question_id"]}',
                  published_at=reviewed.date() if reviewed else today, chunks=chunk_text('\n'.join(lines[1:]), lines[0]),
                  chapter_no=row['chapter_no'], publisher=LEARNING_PUBLISHER,
                  metadata={'question_id': row['question_id'], 'purpose': row.get('purpose'), 'qtype': row['qtype']})


def disclosure_doc(row: dict) -> RagDoc | None:
    body = (row.get('body') or '').strip()
    if not body:
        return None
    header = f'[공시] {row["corp_name"]} {row["report_nm"]} ({row["rcept_dt"].isoformat()})'
    meta = {'stock_code': row.get('stock_code'), 'report_nm': row['report_nm'], 'corp_cls': row.get('corp_cls')}
    if row.get('risk_type'):
        meta['risk_type'] = row['risk_type']
    return RagDoc(kind='disclosure', source_type='disclosure', source_key=row['rcept_no'],
                  title=f'{row["corp_name"]} {row["report_nm"]}', url=DART_URL.format(row['rcept_no']),
                  published_at=row['rcept_dt'], chunks=chunk_text(body, header), corp_code=row['corp_code'],
                  publisher=f'{row["corp_name"]} (DART 전자공시)', metadata=meta)


ITEM_LINE = re.compile(r'^(\d+(?:-\d+)?)\.\s*([^|]+?)\s*\|')


def table_lines(body: str) -> list[str]:
    '''공시 본문의 번호 항목 표 줄(6. 신주 발행가액 | 보통주식 (원) | 16,000)만 모음

    - 번호 없이 이어지는 줄(기타주식 (원) | 5,009)은 앞 번호 항목 이름을 붙임 (항목 이름과 값이 따로 읽히지 않게)
    - ※로 시작하는 부속 설명 뒤의 줄은 다음 번호 항목이 나올 때까지 항목 이름을 붙이지 않고 버림
    '''
    out, item = [], None
    for line in (ln.strip() for ln in body.splitlines()):
        m = ITEM_LINE.match(line)
        if m:
            item = f'{m.group(1)}. {m.group(2)}'
        elif line.startswith('※'):
            item = None
        if item is None or '|' not in line or len(line) > TABLE_LINE_CHARS:
            continue
        out.append(line if m else f'{item} > {line}')
    return out


def disclosure_table_doc(row: dict) -> RagDoc | None:
    '''공시의 번호 항목 표만 모은 검색 문서. 긴 조문 뒤로 밀린 발행가액 같은 값이 요약 표 청크에서 빠지는 문제 보완'''
    lines = table_lines(row.get('body') or '')
    if len(lines) < MIN_TABLE_LINES:
        return None
    doc = disclosure_doc(row)
    header = f'[공시 항목 표] {row["corp_name"]} {row["report_nm"]} ({row["rcept_dt"].isoformat()})'
    return replace(doc, kind='disclosure_table', source_key=f'{row["rcept_no"]}:table',
                   chunks=chunk_text('\n'.join(lines), header, overlap=0, max_chunks=2))


def press_doc(row: dict) -> RagDoc | None:
    '''본문 + 첨부에서 추출한 텍스트. 한국거래소는 본문이 "첨부 참조"라 첨부 텍스트가 실제 내용.
    정책브리핑 첨부는 금융과 무관한 부처 자료(공정위 제재 등)가 검색 상위를 차지해 제외.
    같은 내용의 HWP·PDF 중 하나는 text_status가 duplicate라 extracted만 사용'''
    attachments = (row.get('attachments') or []) if row['source'] in ATTACHMENT_SOURCES else []
    texts = [row.get('body') or ''] + [a.get('text') or '' for a in attachments if a.get('text_status') == 'extracted']
    body = '\n'.join(t.strip() for t in texts if t.strip())
    if not body:
        return None
    publisher = row.get('publisher') or row['source']
    header = f'[보도자료] {publisher} {row["title"]} ({row["published_at"].isoformat()})'
    return RagDoc(kind='press', source_type='press', source_key=f'{row["source"]}:{row["source_key"]}'[:60],
                  title=row['title'], url=row['url'], published_at=row['published_at'], chunks=chunk_text(body, header),
                  publisher=publisher, metadata={'source': row['source']})
