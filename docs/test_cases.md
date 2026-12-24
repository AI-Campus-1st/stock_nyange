# 테스트 케이스

- 대상: 대표 정상·오류·예외 상황과 실제 확인 결과
- T-01~T-52의 조건과 기대 결과는 `docs/tech_spec.md` 10-1과 같은 번호 사용. T-53부터는 이 문서에서 추가한 오류 처리·신규 기능 케이스
- 요구사항 ID는 `docs/requirements.md` 기준

## 1. 실행 결과 요약

| 항목 | 내용 |
|---|---|
| 실행일 | 2026-12-24 |
| 기준 코드 | `00017fa` (develop)에 관리자 웹 뉴스 업로드와 자동 테스트 8건을 추가한 상태 |
| 실행 환경 | Windows 11, Python 3.12.10, pytest 9.2.0. `joblib`이 필요한 `test_ml_filter.py`, `test_train_community.py`는 Docker 컨테이너에서 실행 |
| backend 테스트 | 350건 통과, 실패 0건 |
| 파이프라인·관리자·마이그레이션 테스트 | 607건 통과, 실패 0건 |
| CI | `00017fa`의 GitHub Actions 통과. 추가한 8건은 CI 실행 전 ([실행 기록](https://github.com/AI-Campus-1st/stock_nyange/actions/runs/51470721044)) |

| 구분 | 통과 | 일부 통과 | 미확인 | 합계 |
|---|---|---|---|---|
| 정상 | 33 | 3 | 1 | 37 |
| 예외 | 22 | 6 | 1 | 29 |
| 오류 | 4 | 0 | 0 | 4 |
| 합계 | 59 | 9 | 2 | 70 |

### 확인 열의 뜻

| 값 | 뜻 |
|---|---|
| 통과 | 기대 결과를 자동 테스트 또는 브라우저 수동 확인(3-1)으로 확인 |
| 일부 통과 | 기대 결과 중 일부만 자동 테스트로 확인. 남은 부분은 3절에 기재 |
| 미확인 | 확인한 기록 없음. 확인 방법은 3절에 기재 |

### 테스트 조건

- backend 테스트는 메모리 SQLite와 가짜 LLM·가짜 검색 결과 사용. 실제 PostgreSQL·pgvector와 OpenAI 응답은 확인 범위 밖
- T-44의 결제 완료 주문 조건은 조회 SQL의 조건 문구로 확인. 실제 DB 조회 결과는 확인 범위 밖
- 화면 표시와 브라우저 동작은 자동 테스트 없음. "통과"는 API·계산 로직 기준

### 실행 방법

- 의존성은 `backend/requirements.txt`, `pipeline/requirements.txt`, `pipeline/requirements-nodeps.txt`(`--no-deps`), `admin/requirements.txt` 모두 필요 (`.github/workflows/ci.yml`과 같음)

```bash
pytest tests -q
```

```bash
cd backend && pytest -q
```

## 2. 테스트 케이스

### 2-1. 학습 (체험·레슨·단어장·도전·수료)

| ID | 구분 | 입력·실행 조건 | 기대 결과 | 요구사항 | 확인 | 근거 |
|---|---|---|---|---|---|---|
| T-01 | 정상 | 체험 모드로 1장 첫 레슨 완료 | 테스트 5문제와 결과 제공, 학습 기록을 DB에 저장하지 않음 | F-01, F-34 | 통과 | `test_trial.py`: `test_trial_lesson_kept_in_session_only` |
| T-02 | 예외 | 체험 완료 후 레슨 다시 시작 | `403 TRIAL_ALREADY_USED` | F-01 | 통과 | `test_trial.py`: `test_trial_only_once` |
| T-03 | 정상 | 로그인 사용자가 오늘의 레슨 완료 | 경험치 증가, 이번 주 학습일 1 증가, 추가 학습 4회 남음, 단어장에 5단어 추가 | F-34, F-38, F-43 | 통과 | `test_xp.py`: `test_xp_from_answers_and_completion`, `test_lessons.py`: `test_learn_today_and_chapters`, `test_words.py`: `test_summary_and_filters` |
| T-04 | 정상 | 오늘의 레슨 완료 후 추가 학습 시작 | 다음 레슨 시작, `session_kind = 'extra'` 기록, 남은 횟수 1 감소 | F-34 | 통과 | `test_lessons.py`: `test_today_and_extra_rules`, `test_extra_start_is_recorded_and_uses_one_chance` |
| T-05 | 예외 | 추가 학습 4회 사용 후 다음 레슨 시작 | `409 EXTRA_LIMIT_REACHED`, 다시 보기 가능, 자정 이후 오늘의 레슨 열림 | F-34 | 통과 | `test_lessons.py`: `test_today_and_extra_rules`, `test_after_extra_limit_review_and_next_day_lesson_open` |
| T-06 | 예외 | 오늘의 레슨 완료 전 추가 학습 요청 | `409 TODAY_LESSON_REQUIRED` | F-34 | 통과 | `test_lessons.py`: `test_today_and_extra_rules` |
| T-07 | 정상 | 어제 틀린 단어가 있는 사용자의 오늘 테스트 | 틀린 문항을 먼저 넣고 남은 칸을 새 단어로 채움, 단어 카드는 출제 문항과 1:1 | F-37 | 통과 | `test_lessons.py`: `test_cards_match_questions` (4단어를 틀린 경우) |
| T-08 | 정상 | 맞힌 단어를 복습에서 틀림 → 다음 날 맞힘 | 다음 날 같은 문항 재출제, 맞힌 뒤 `correct`로 바뀌고 간격(5·15·30일)에 맞춰 다른 문항으로 복습 | F-37, F-43 | 통과 | `test_lessons.py`: `test_correct_words_reviewed_with_another_question`, `test_review_interval_by_correct_count` |
| T-09 | 예외 | 오늘 틀린 단어가 있는 날의 추가 학습 | 오늘 틀린 단어는 출제되지 않음 | F-37 | 통과 | `test_lessons.py`: `test_word_missed_today_not_in_same_day_extra` |
| T-10 | 정상 | 틀린 문항 재출제 | 다음 날 같은 문항이 `retry = true`로 출제 | F-37 | 통과 | `test_lessons.py`: `test_retry_questions_come_first_next_day_and_words_without_questions_skipped` |
| T-11 | 정상 | 단어장 조회 | 배운 단어 전부 표시, 상태·챕터·검색어 필터 동작 | F-43 | 통과 | `test_words.py`: `test_summary_and_filters`, `test_api_routes` |
| T-12 | 정상 | 챕터 마지막 레슨 완료 | 챕터 완료 배지, 그 챕터 도전 열림, 1·2장을 모두 마치면 3장 열림 | F-34, F-38, F-44 | 통과 | `test_badges.py`: `test_first_lesson_and_chapter_badges`, `test_challenge.py`: `test_types_list`, `test_rewards.py`: `test_chapter_unlock_coins_and_graduation` |
| T-13 | 예외 | 완료하지 않은 챕터의 도전 요청 | `403 LESSON_LOCKED` | F-44 | 통과 | `test_challenge.py`: `test_locked_before_chapter_done` |
| T-14 | 정상 | 모든 레슨을 마친 사용자의 학습 탭 요청 | 출제할 단어가 있으면 `graduated = true`와 함께 반복 레슨을 오늘의 레슨으로 응답 | F-39 | 통과 | `test_lessons.py`: `test_lessons_repeat_after_all_completed`, `test_graduated_flag_with_repeat_lesson` |
| T-15 | 정상 | 3장 원인 공시 문항 생성 | 정답이 연결된 원인 공시, 해설에 인과 단정 표현 없음 | F-36 | 통과 | `test_build_questions.py`: `test_build_jump_cause`, `test_jump_cause_explanation_has_no_causal_claim` |
| T-16 | 예외 | 검수 미완료 문항 | 도전에는 출제되지 않음. 단어 테스트에는 출제되고 검수 결과가 수정 필요·폐기인 문항만 제외 | F-34, F-36 | 통과 | `test_challenge.py`: `test_types_list`, `test_answer_errors`, `test_lessons.py`: `test_unreviewed_served_but_rejected_excluded` |
| T-17 | 예외 | 도전 유형에 출제할 문항 없음 | 그 유형만 `data_status = not_available`, 다른 유형 정상 | F-44, F-22 | 통과 | `test_challenge.py`: `test_types_list` |
| T-18 | 정상 | 1~3장 레슨 모두 완료 | 수료일 기록, 보상 종목 지급 1회, 다음 날 수익률 계산 | F-39 | 통과 | `test_rewards.py`: `test_chapter_unlock_coins_and_graduation`, `test_options_claim_and_mock_account`, `test_mock_account_valuation` |
| T-28 | 예외 | 주간 목표를 달성하지 못한 주 발생 | 연속 달성 주가 0으로 표시되고 다음 달성 때 1부터 다시 시작, 경험치·배지 유지 | F-38 | 통과 | `test_xp.py`: `test_update_streak`, `test_current_streak`, `test_xp_and_badges_kept_after_streak_breaks` |

### 2-2. 계정·관심 종목

| ID | 구분 | 입력·실행 조건 | 기대 결과 | 요구사항 | 확인 | 근거 |
|---|---|---|---|---|---|---|
| T-19 | 정상 | 수료 사용자가 관심 종목 등록 | 관심 종목 목록과 업종 대장주 비교에 해당 종목 포함 | F-02, F-33 | 통과 | `test_watchlist.py`: `test_add_list_delete`, `test_peers.py`: `test_peers_excludes_self_and_compares` |
| T-23 | 정상 | 회원탈퇴 | 계정·학습 기록·단어장·관심 종목·보상 삭제, 로그아웃 후 체험 모드 | F-03 | 통과 | `test_accounts.py`: `test_withdraw_deletes_account_and_keeps_reports`, `test_withdraw_deletes_words_watchlist_and_rewards` |
| T-24 | 정상 | 체험 레슨 후 가입 → 기록 저장 | 세션 기록을 DB로 1회 이관, 회원 레슨과 같은 보상 | F-01, F-03 | 통과 | `test_trial.py`: `test_import_trial_like_member_lesson` |
| T-27 | 예외 | 업종 시가총액 1위 종목의 대장주 비교 | 자신을 뺀 다음 순위 3개 표시 | F-33 | 통과 | `test_sector_trend.py`: `test_leaders_excluding_fills_next_rank` |
| T-29 | 예외 | 비로그인 사용자가 프로필 요청 | `401 UNAUTHORIZED`, 화면은 "로그인하면 열려요" | F-03, F-45 | 일부 통과 | `test_profile.py`: `test_requires_login` |
| T-41 | 정상 | 관리자가 임시 비밀번호 발급 → 회원 로그인 | 새 비밀번호 설정 전 다른 API `403 PASSWORD_CHANGE_REQUIRED`, 24시간 후 `401 TEMP_PASSWORD_EXPIRED`, 원문은 감사 기록에 없음 | F-03, F-53 | 통과 | `test_accounts.py`: `test_temp_password_must_change_first`, `test_suspended_and_temp_password`, `test_admin_security.py`: `test_temp_password_expiry`, `test_admin_db.py`: `test_temp_password_is_not_saved_as_plain_text` |
| T-46 | 정상 | 탈퇴 설문 응답 후 회원탈퇴 | 회원 ID 없이 설문 저장, 설문 없이도 탈퇴 성공, 버그 제보는 작성자만 비우고 유지 | F-03, F-53 | 통과 | `test_accounts.py`: `test_withdraw_deletes_account_and_keeps_reports`, `test_withdraw_survey_is_optional` |
| T-51 | 정상 | 로그인 회원이 비밀번호 변경 | 현재 비밀번호가 틀리면 `400 WRONG_PASSWORD`, 성공하면 현재 세션 유지·다른 세션 삭제 | F-03 | 통과 | `test_accounts.py`: `test_change_password` |

### 2-3. RAG 챗봇

| ID | 구분 | 입력·실행 조건 | 기대 결과 | 요구사항 | 확인 | 근거 |
|---|---|---|---|---|---|---|
| T-20 | 예외 | 근거 문서가 없는 질문 | 사실 질문은 거절, 개념 질문은 일반 설명임을 표시하고 설명 | F-16 | 일부 통과 | `test_chat.py`: `test_fact_without_evidence_is_refused`, `test_concept_without_evidence_gets_general_explanation` |
| T-21 | 예외 | 매매 권유 질문 | 권유 거절. LLM이 놓쳐도 규칙으로 거절 | F-18 | 일부 통과 | `test_chat.py`: `test_advice_detected_by_rule_even_if_llm_misses`, `test_advice_without_evidence_only_refuses` |
| T-22 | 정상 | 배운 개념 질문 | [학습 자료] 출처로 답변 | F-13, F-14 | 일부 통과 | `test_chat.py`: `test_grounded_answer_with_source_cards` |
| T-25 | 정상 | 챗봇 대화 → 닫기 → 화면 이동 → 다시 열기 | 대화 유지 | F-25 | 통과 | 브라우저 수동 확인 (3-1) |
| T-40 | 예외 | 비로그인 사용자의 챗봇 질문 | `401` 응답 | F-25 | 통과 | `test_chat.py`: `test_requires_login` |
| T-48 | 예외 | 주식·금융과 무관한 질문, 앱 사용법 질문 | 잡담은 검색 없이 차단 문구, 앱 사용법은 고정 안내 | F-13 | 통과 | `test_chat.py`: `test_off_topic_is_blocked_without_search`, `test_app_help_returns_fixed_guide` |
| T-49 | 예외 | 문제 풀이 중 챗봇 질문 | `409 QUIZ_IN_PROGRESS`, LLM 호출 없음, 풀이 종료 후 사용 가능 | F-25 | 통과 | `test_chat.py`: `test_quiz_lock_blocks_chat_and_unlocks` |
| T-50 | 정상 | RAG 자료 적재 재실행 | 바뀐 문서만 임베딩, 출제 중지 문항은 `public_docs`에서 삭제 | F-13 | 일부 통과 | `test_rag_docs.py`: `test_content_hash_changes_with_content_and_model` |
| T-52 | 정상 | 사용자 점수 1099.99·1100·1299.99·1300인 회원의 질문 | 설명 깊이가 기초·보통·보통·심화로 적용 | F-13 | 통과 | `test_chat.py`: `test_answer_depth_follows_user_rating` |
| T-63 | 정상 | 회사명 또는 날짜가 있는 보도자료 질문 (신규상장 회사의 거래 시작일, 특정일의 사이드카 발동 시각) | 회사명이 든 보도자료나 그날 발표한 보도자료를 근거로 [보도자료] 출처와 함께 답변 | F-13, F-14 | 통과 | `test_chat.py`: `test_company_question_adds_press_with_company_name`, `test_dated_question_without_company_prefers_press_of_that_day` |
| T-64 | 정상 | 같은 공시의 본문과 항목 표를 함께 인용한 답변 | 원문 주소가 같은 근거는 출처 카드 1장, 다른 공시는 따로 표시 | F-14 | 통과 | `test_chat.py`: `test_source_cards_merge_by_original_link` |
| T-65 | 정상 | 지정 전 예고 공시와 지정 사실을 적은 공시가 모두 있는 회사에 관리종목 지정 이유 질문 | 지정 사실을 적은 공시를 근거에 넣어 지정일과 사유로 답변 | F-13, F-14 | 통과 | `test_chat.py`: `test_company_question_adds_disclosures_with_keywords`, 실제 답변은 `docs/experiments.md` RAG-03 |
| T-66 | 예외 | 회사를 별칭('네이버')으로 묻거나, 분류 LLM이 회사명에 종목코드를 붙이거나 다른 회사의 코드를 준 질문 | 질문의 회사명을 먼저 찾고, 없을 때만 종목코드로 찾아 그 회사 자료로 답변 | F-13, F-14 | 통과 | `test_chat.py`: `test_route_separates_company_name_and_code`, `test_company_name_is_looked_up_before_llm_code`, 실제 회사 인식 비교는 `docs/experiments.md` RAG-04 |
| T-67 | 정상 | 회사의 최근 공시를 묻는 질문 (종류를 정한 질문, "최근 공시 알려줘") | 같은 종류의 최신 공시를 근거에 넣어 답변. 예전 결정을 고친 정정 공시는 새 결정으로 답하지 않음 | F-13, F-14 | 통과 | `test_chat.py`: `test_recent_question_adds_latest_filing`, `test_recent_filings_picks_latest_of_the_most_similar_kinds`, `test_asks_any_kind`, `test_cap_per_date`, 실제 답변 비교는 `docs/experiments.md` RAG-05, RAG-07 |
| T-68 | 정상 | 회사를 별칭 '포스코', 'POSCO', '엔씨', 'NC소프트', '삼성바이오', '에코프로BM', 'YG'로 묻는 질문 | 별칭 표에 연결한 회사의 공시로 답변. 이름이 비슷한 'YG PLUS'는 그 회사로 답변. 자회사 포스코의 공시를 POSCO홀딩스의 내용으로 답하지 않음 | F-13, F-14 | 통과 | `test_chat.py`: `test_company_alias_is_looked_up_before_llm_code`, `test_prompt_names_company_when_question_uses_alias`, 실제 답변 비교는 `docs/experiments.md` RAG-06 |

### 2-4. 커뮤니티 (심화)

| ID | 구분 | 입력·실행 조건 | 기대 결과 | 요구사항 | 확인 | 근거 |
|---|---|---|---|---|---|---|
| T-30 | 정상 | 종목을 지정해 정상 글 작성 | 바로 게시, 종목 게시판에 표시, 판별 기록 1건 | F-46, F-47, F-49 | 통과 | `test_community.py`: `test_llm_verdicts`, `test_stock_board` |
| T-31 | 예외 | 매수 권유 글 작성 | 게시 유지, `advice` 판별 기록, 관리자 [투자 권유 판별]에 표시 | F-48, F-49 | 일부 통과 | `test_community.py`: `test_llm_verdicts` |
| T-32 | 예외 | 게시된 글을 다른 사용자가 신고 | 신고 직후 상태 변화 없음, 다음 DB 스캔에서 우선 재판별 | F-48 | 일부 통과 | `test_community.py`: `test_reports` |
| T-33 | 예외 | LLM 실패 중 금칙어 없는 글 작성 | 판별 대기(`pending`)로 게시, 다음 DB 스캔에서 재판별 | F-48, F-49, F-22 | 일부 통과 | `test_community.py`: `test_llm_failure_is_pending` |
| T-34 | 예외 | 비로그인 사용자의 글 목록·상세·작성·좋아요 요청 | 모두 `401 UNAUTHORIZED` | F-46 | 통과 | `test_community.py`: `test_requires_login` |
| T-35 | 정상 | 판별 기준 버전 변경 후 DB 스캔 | 이전 버전으로 판별한 글을 처리 한도만큼 재판별, 중복 판별 없음 | F-48 | 미확인 | - |

### 2-5. 냥이 꾸미기·코인

| ID | 구분 | 입력·실행 조건 | 기대 결과 | 요구사항 | 확인 | 근거 |
|---|---|---|---|---|---|---|
| T-36 | 정상 | 코인으로 아이템 구매 후 착용 | 잔액 차감, 사용 내역 기록, 착용 상태 유지 | F-50, F-51 | 통과 | `test_store.py`: `test_purchase_uses_free_coins_first`, `test_equip_requires_ownership_and_slot` |
| T-37 | 예외 | 코인이 부족한 상태에서 구매 | `409 INSUFFICIENT_COINS`, 잔액 변화 없음 | F-50 | 통과 | `test_store.py`: `test_purchase_insufficient_coins` |
| T-38 | 예외 | 같은 아이템 재구매, 같은 사건 재적립, 동시 첫 요청 | 재구매 `409 ALREADY_OWNED`, 적립 1회, 사용자 1명만 생성 | F-50, F-51 | 통과 | `test_store.py`: `test_purchase_twice_rejected`, `test_award_coins_once_per_event`, `test_concurrent_first_requests_create_one_user` |
| T-39 | 예외 | 모의 결제 같은 주문 반복 승인, 금액 위조 | 충전 코인 1회만 지급, 금액 위조는 `400 AMOUNT_MISMATCH` | F-52 | 통과 | `test_store.py`: `test_coin_charge_with_mock_payment`, `test_coin_charge_amount_mismatch` |

### 2-6. 관리자 웹

| ID | 구분 | 입력·실행 조건 | 기대 결과 | 요구사항 | 확인 | 근거 |
|---|---|---|---|---|---|---|
| T-42 | 정상 | 도배 계정, 정상 학습자, 협조 계정 가상 데이터 | 도배 계정은 높음, 정상 학습자는 낮음, 협조 계정은 한 묶음으로 표시 | F-53 | 통과 | `test_admin_signals.py`: `test_single_stock_spammer_scores_high_with_reasons`, `test_normal_users_stay_low`, `test_coordinated_accounts_grouped_and_flagged` |
| T-43 | 예외 | 관리자 로그인 5회 실패 | 15분 잠금과 남은 시간 안내, 실패를 감사 기록에 저장 | F-53 | 통과 | `test_admin_login.py`: `test_lock_lasts_from_limit_failure`, `test_long_username_fails_without_db_error` |
| T-44 | 정상 | 가상 활동·학습·주문 데이터로 통계 계산 | 활동 사용자 수, 이탈 판정, 이탈 직전 행동, 잔존율, 결제 완료 주문만 매출 합산 | F-53 | 통과 | `test_admin_analytics.py`: `test_active_series_windows`, `test_lifetimes_and_churn`, `test_churn_flags_and_stop_point`, `test_revenue_summary`, `test_admin_db.py`: `test_revenue_query_reads_paid_orders_only` |
| T-45 | 정상 | 회원이 버그 제보 → 관리자 확인 | 제보 저장, 하루 11번째는 `429 RATE_LIMITED`, 관리자 화면에 새 제보 수 표시 | F-53 | 일부 통과 | `test_bug_reports.py`: `test_create_report`, `test_daily_limit_resets_at_kst_midnight` |
| T-47 | 정상 | 회원이 문항 신고 → 관리자가 출제 중지 → 재개 | 신고 저장, 재신고 `409 ALREADY_REPORTED`, 중지 문항은 출제되지 않음, 재개 후 다시 출제, 감사 기록 저장 | F-36, F-53 | 통과 | `test_question_reports.py`: `test_report_saved`, `test_already_reported`, `test_lessons.py`: `test_paused_retry_question_not_served`, `test_challenge.py`: `test_paused_challenge_not_served`, `test_admin_db.py`: `test_pause_and_resume_are_audited`, `test_lessons.py`: `test_resumed_question_served_again` |
| T-69 | 정상 | 관리자가 빅카인즈 엑셀 업로드, 기간이 겹치는 기사 포함 | `load_raw.py news`와 같은 행으로 적재, 이미 있는 기사는 중복 없이 갱신, 감사 기록 저장 | F-53 | 통과 | `test_admin_news.py`: `test_rows_match_load_raw`, `test_save_counts_new_and_updated_and_audits` |
| T-70 | 예외 | 칼럼이 빠진 엑셀, 식별자·일자가 깨진 행, 엑셀이 아닌 파일 업로드 | 사유를 표시하고 파일 전체를 적재하지 않음 | F-53 | 통과 | `test_admin_news.py`: `test_missing_column_is_rejected`, `test_one_broken_row_rejects_whole_file`, `test_empty_or_non_excel_file_is_rejected` |

### 2-7. 공통 오류 처리와 신규 기능

| ID | 구분 | 입력·실행 조건 | 기대 결과 | 요구사항 | 확인 | 근거 |
|---|---|---|---|---|---|---|
| T-26 | 예외 | 오프라인 상태에서 앱 실행 | 앱 틀과 연결 안내 표시, API 응답은 캐시하지 않음 | F-45, F-22 | 미확인 | - |
| T-53 | 오류 | 형식이 잘못된 값 입력 | `422 VALIDATION_ERROR`, 잘못된 항목 이름만 안내하고 입력 값은 응답에 포함하지 않음 | F-22 | 통과 | `test_errors.py`: `test_validation_error_uses_service_format` |
| T-54 | 오류 | JSON 문법이 깨진 요청 | `400 INVALID_BODY` | F-22 | 통과 | `test_errors.py`: `test_unparsable_body` |
| T-55 | 오류 | LLM API 실패 중 챗봇 질문 | `503 LLM_UNAVAILABLE` | F-22, F-25 | 통과 | `test_chat.py`: `test_llm_failure_returns_503` |
| T-56 | 예외 | 챗봇 하루 질문 횟수 초과 | `429` 응답 | F-25 | 통과 | `test_chat.py`: `test_daily_limit` |
| T-57 | 오류 | 배치 중 한 단계 실패 | 나머지 단계는 계속 실행, 실패한 단계 이름 반환 | F-23, F-22 | 통과 | `test_run_all.py`: `test_failed_step_does_not_stop_next_steps` |
| T-58 | 예외 | 시세 수집이 하루 넘게 실패 | 마지막 저장 데이터의 기준일을 유지하고 오래된 데이터로 표시(`stale = true`) | F-22, F-23 | 통과 | `test_data_status.py`: `test_stale_after_failed_runs` |
| T-59 | 정상 | 오늘의 문제를 모두 풀이 | 경험치 10·코인 10을 1회 지급, 다시 제출하면 채점만 | F-57 | 통과 | `test_news.py`: `test_member_reward_when_all_solved`, `test_reward_only_once_for_the_same_cards` |
| T-60 | 정상 | 관심 업종 선택 후 홈 탭 조회 | 선택한 업종의 뉴스 카드 표시, 없는 업종은 `SECTOR_NOT_FOUND` | F-58 | 통과 | `test_news.py`: `test_sector_list_and_choice` |
| T-61 | 정상 | 주간 리더보드 동점 발생, 다음 주 시작 | 먼저 도달한 사용자가 위 순위, 다음 주는 0점부터, 순위 보상은 1회 | F-56 | 통과 | `test_leaderboard.py`: `test_rank_ties_first_reached_and_week_reset` |
| T-62 | 예외 | 없는 종목·중복 종목·30종목 초과 등록 | `STOCK_NOT_FOUND`, `ALREADY_IN_WATCHLIST`, `WATCHLIST_FULL` | F-02, F-22 | 통과 | `test_watchlist.py`: `test_add_errors` |

## 3. 남은 확인 항목

### 3-1. 수동 확인 필요 (브라우저)

| ID | 확인 방법 | 결과 |
|---|---|---|
| T-25 | 로그인 → 챗봇에 질문 → 창 닫기 → 다른 탭 이동 → 챗봇 다시 열기 → 이전 대화 표시 확인 | 통과 (2026-12-23, 로컬 DB). 질문 11개와 출처 카드 유지. 새로 고침 후에도 대화와 웹 검색 질문 앞의 "일반 정보 찾아보기:" 표시 유지 |
| T-26 | 배포용 빌드로 한 번 접속 → 개발자 도구 Network를 Offline으로 변경 → 새로고침 → 앱 틀과 연결 안내 표시 확인. Cache Storage에 `/api` 응답이 없는지 확인 | |
| T-29 | 로그아웃 상태에서 오른쪽 위 사람 아이콘 선택 → "로그인하면 열려요" 표시 확인 (API의 `401` 응답은 자동 테스트로 확인) | |

### 3-2. 실제 DB·LLM으로 확인 필요

| ID | 아직 확인하지 않은 내용 |
|---|---|
| T-20, T-21, T-22 | 실제 LLM 답변은 `docs/experiments.md` RAG-07에서 측정. 거절 15/15, 학습 자료 근거 일치 15/15. 답변 판정에 대한 팀원 확인 필요. 화면 표시는 T-21, T-22와 T-20의 사실 질문(거절, 웹 검색 버튼)까지 확인했고, T-20의 [일반 설명] 표시는 미확인 |
| T-31, T-45 | 관리자 웹 화면의 투자 권유 목록과 새 제보 수 표시 |
| T-32, T-33, T-35 | DB 스캔(`pipeline/llm/scan_community.py`)의 재판별 대상 선택과 상태 갱신 |
| T-50 | 재적재 때 바뀐 문서만 임베딩하고 출제 중지 문항을 삭제하는지 |

- T-31의 판별 정확도는 실제 LLM으로 측정 완료: 표본 100건을 3회 판별해 위반 재현율 100%, 정상 글 오판별 0% (`docs/experiments.md` MOD-04)
