// 마스코트 + 착용 아이템을 한 SVG에 겹쳐 그림
// - 아래부터: 배경 슬롯 → 냥이 전신 그림 → 옷·목·안경·모자·소품 슬롯 순서 (store_items.json의 layer)
// - 아이템 그림은 저장소 JSON의 고정 SVG 조각만 사용 (사용자 입력이 아니므로 직접 삽입)
import { CANVAS, ITEM_SVG, SLOTS } from './catalog.js'

export default function MascotAvatar({ equipped = {}, width = 280, title = '냥이' }) {
  const height = Math.round((width * CANVAS.height) / CANVAS.width)
  const layers = SLOTS.map((s) => ({ slot: s.slot, itemId: equipped[s.slot] })).filter((l) => l.itemId && ITEM_SVG[l.itemId])
  const background = layers.find((l) => l.slot === 'background')
  const overlays = layers.filter((l) => l.slot !== 'background')

  return (
    <svg
      className="mascot"
      viewBox={`0 0 ${CANVAS.width} ${CANVAS.height}`}
      width={width}
      height={height}
      role="img"
      aria-label={title}
    >
      {background && <g dangerouslySetInnerHTML={{ __html: ITEM_SVG[background.itemId] }} />}
      <image href={`/${CANVAS.base_image}`} width={CANVAS.width} height={CANVAS.height} />
      {overlays.map((l) => (
        <g key={l.slot} dangerouslySetInnerHTML={{ __html: ITEM_SVG[l.itemId] }} />
      ))}
    </svg>
  )
}
