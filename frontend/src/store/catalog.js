// 아이템 그림·슬롯 정보: 저장소 shared/store_items.json을 backend와 함께 사용
import catalog from '../../../shared/store_items.json'

export const CANVAS = catalog.canvas
export const SLOTS = [...catalog.slots].sort((a, b) => a.layer - b.layer)
export const SLOT_NAME = Object.fromEntries(catalog.slots.map((s) => [s.slot, s.name]))
// 옷 중에는 냥이 전신 그림을 통째로 바꾸는 것이 있음 (외투 자락이 사라지는 후드티)
export const ITEM_BASE = Object.fromEntries(catalog.items.filter((i) => i.base_image).map((i) => [i.item_id, i.base_image]))
export const ITEM_SVG = Object.fromEntries(catalog.items.map((i) => [i.item_id, i.svg]))

