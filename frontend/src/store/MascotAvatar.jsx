// 마스코트 + 착용 아이템을 한 SVG에 겹쳐 그림
// - 아래부터: 배경 슬롯 → 냥이 전신 그림 → 옷·목·안경·모자·소품 슬롯 순서 (store_items.json의 layer)
// - 옷에 base_image가 있으면 냥이 전신 그림을 그 그림으로 바꿈
// - face: 얼굴 부분만 정사각형으로 잘라 표시 (커뮤니티 작성자처럼 아주 작은 크기)
// - 배경을 착용하면 has-bg 클래스를 붙이고, 배경이 그림 칸을 빈틈없이 채우도록 넘치는 부분을 자름 (slice)
// - 아이템 그림은 저장소 JSON의 고정 SVG 조각만 사용 (사용자 입력이 아니므로 직접 삽입)
import { CANVAS, ITEM_BASE, ITEM_SVG, SLOTS } from './catalog.js'

const FACE_BOX = '290 0 430 430' // 그림에서 모자와 얼굴이 있는 자리: x, y, 폭, 높이

export default function MascotAvatar({ equipped = {}, width = 280, title = '냥이', face = false }) {
  const height = face ? width : Math.round((width * CANVAS.height) / CANVAS.width)
  const layers = SLOTS.map((s) => ({ slot: s.slot, itemId: equipped[s.slot] })).filter((l) => l.itemId && ITEM_SVG[l.itemId])
  const background = layers.find((l) => l.slot === 'background')
  const overlays = layers.filter((l) => l.slot !== 'background')

  return (
    <svg
      className={background ? 'mascot has-bg' : 'mascot'}
      viewBox={face ? FACE_BOX : `0 0 ${CANVAS.width} ${CANVAS.height}`}
      preserveAspectRatio={background ? 'xMidYMid slice' : undefined}
      width={width}
      height={height}
      role="img"
      aria-label={title}
    >
      {background && <g dangerouslySetInnerHTML={{ __html: ITEM_SVG[background.itemId] }} />}
      <image href={`/${ITEM_BASE[equipped.outfit] ?? CANVAS.base_image}`} width={CANVAS.width} height={CANVAS.height} />
      {overlays.map((l) => (
        <g key={l.slot} dangerouslySetInnerHTML={{ __html: ITEM_SVG[l.itemId] }} />
      ))}
    </svg>
  )
}
