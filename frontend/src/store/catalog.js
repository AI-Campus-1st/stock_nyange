// 아이템 그림·슬롯 정보: 저장소 shared/store_items.json을 backend와 함께 사용
import catalog from '../../../shared/store_items.json'

export const CANVAS = catalog.canvas
export const SLOTS = [...catalog.slots].sort((a, b) => a.layer - b.layer)
export const SLOT_NAME = Object.fromEntries(catalog.slots.map((s) => [s.slot, s.name]))
export const ITEM_SVG = Object.fromEntries(catalog.items.map((i) => [i.item_id, i.svg]))

export const REASON_LABEL = {
  lesson_complete: '레슨 완료',
  word_correct: '단어 정답',
  chapter_complete: '챕터 완료',
  streak_7: '7일 연속 학습',
  course_complete: '수료',
  item_purchase: '아이템 구매',
  coin_charge: '코인 충전',
}
