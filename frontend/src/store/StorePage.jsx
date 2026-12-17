// 냥이 꾸미기: 스토어(구매)와 옷장(보유 아이템 착용) 화면
// - 장 완료 해금 아이템(unlock_chapter)은 구매 대신 그 장을 끝내면 받음. 받기 전에는 "N장 완료 시 해금" 잠금 표시와 입어 보기만
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import MascotAvatar from './MascotAvatar.jsx'
import { SLOTS, SLOT_NAME } from './catalog.js'

// 구매 실패 중 화면 목록이 서버보다 뒤처졌다는 뜻의 오류 코드: 안내와 함께 목록을 다시 불러옴
// - ALREADY_OWNED: 다른 기기에서 이미 산 아이템
// - ITEM_NOT_FOUND: 운영자가 판매를 중지한 아이템 (다시 불러오면 스토어에서 빠지고 옷장에만 남음)
// - ITEM_NOT_FOR_SALE: 장 완료로 받는 아이템 (다시 불러오면 받은 경우 보유로 표시)
const RELOAD_ON_ERROR = new Set(['ALREADY_OWNED', 'ITEM_NOT_FOUND', 'ITEM_NOT_FOR_SALE'])

// 목적격 조사: 마지막 글자에 받침이 있으면 '을', 없으면 '를'. 한글로 끝나지 않으면 '을(를)'
function withObject(word) {
  const code = word.charCodeAt(word.length - 1) - 0xac00
  if (code < 0 || code > 11171) return `${word}을(를)`
  return `${word}${code % 28 ? '을' : '를'}`
}

export default function StorePage({ wallet, onWalletChange, onNeedCoins }) {
  const [items, setItems] = useState([])
  const [equipped, setEquipped] = useState({})
  const [tab, setTab] = useState('store')
  const [slotFilter, setSlotFilter] = useState('all')
  const [preview, setPreview] = useState(null)
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const [itemList, avatar] = await Promise.all([api.items(), api.avatar()])
      setItems(itemList)
      setEquipped(avatar.equipped)
    } catch (e) {
      setMessage({ type: 'error', text: e.message })
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  // 판매 중지 아이템은 스토어에서 숨기고 옷장에만 표시
  const visible = useMemo(
    () =>
      items
        .filter((i) => (tab === 'closet' ? i.owned : i.on_sale))
        .filter((i) => slotFilter === 'all' || i.slot === slotFilter),
    [items, tab, slotFilter],
  )

  const shown = preview ? { ...equipped, [preview.slot]: preview.item_id } : equipped

  async function run(action, successText) {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      await load()
      setMessage({ type: 'ok', text: successText })
    } catch (e) {
      setMessage({ type: 'error', text: e.message, code: e.code })
      // 화면 목록이 서버보다 뒤처진 경우 다시 불러옴 (RELOAD_ON_ERROR)
      if (RELOAD_ON_ERROR.has(e.code)) await load()
    } finally {
      setBusy(false)
    }
  }

  const buy = (item) =>
    run(async () => {
      const res = await api.purchase(item.item_id)
      onWalletChange(res.wallet)
      setPreview(null)
    }, `${withObject(item.name)} 샀어요. 옷장에서 입혀 보세요`)

  const equip = (item) =>
    run(async () => {
      await api.equip(item.slot, item.item_id)
      setPreview(null)
    }, `${withObject(item.name)} 입혔어요`)

  const unequip = (item) => run(() => api.unequip(item.slot), `${withObject(item.name)} 벗겼어요`)

  return (
    <div className="store">
      <section className="stage">
        <MascotAvatar equipped={shown} width={300} title="착용 미리보기" />
        {preview && (
          <div className="preview-bar">
            <span>미리 입어 보는 중: {preview.name}</span>
            <button type="button" className="link" onClick={() => setPreview(null)}>
              그만 보기
            </button>
          </div>
        )}
      </section>

      <section className="shelf">
        <div className="tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === 'store'} onClick={() => setTab('store')}>
            스토어
          </button>
          <button type="button" role="tab" aria-selected={tab === 'closet'} onClick={() => setTab('closet')}>
            내 옷장 ({items.filter((i) => i.owned).length})
          </button>
        </div>
        <div className="chips">
          <button type="button" aria-pressed={slotFilter === 'all'} onClick={() => setSlotFilter('all')}>
            전체
          </button>
          {SLOTS.map((s) => (
            <button key={s.slot} type="button" aria-pressed={slotFilter === s.slot} onClick={() => setSlotFilter(s.slot)}>
              {s.name}
            </button>
          ))}
        </div>

        {message && (
          <div className={`notice ${message.type}`} role="status">
            {message.text}
            {message.code === 'INSUFFICIENT_COINS' && (
              <button type="button" className="link" onClick={onNeedCoins}>
                코인 충전하기
              </button>
            )}
          </div>
        )}

        {visible.length === 0 ? (
          <p className="muted">{tab === 'closet' ? '아직 가진 아이템이 없어요. 스토어에서 골라 보세요' : '아이템이 없어요'}</p>
        ) : (
          <ul className="grid">
            {visible.map((item) => {
              const affordable = wallet && wallet.total_coins >= item.price
              const locked = !item.owned && item.unlock_chapter != null
              return (
                <li key={item.item_id} className={`card ${item.equipped ? 'is-equipped' : ''}`}>
                  <MascotAvatar equipped={{ [item.slot]: item.item_id }} width={110} title={item.name} />
                  <div className="card-body">
                    <strong>{item.name}</strong>
                    <span className="muted small">
                      {SLOT_NAME[item.slot]} · {item.description}
                    </span>
                    {locked && <span className="price">{item.unlock_chapter}장 완료 시 해금</span>}
                    {!item.owned && !locked && <span className="price">{item.price.toLocaleString()} 코인</span>}
                    <div className="actions">
                      {!item.owned && (
                        <>
                          <button type="button" onClick={() => setPreview(item)} disabled={busy}>
                            입어 보기
                          </button>
                          {!locked && (
                            <button type="button" className="primary" onClick={() => buy(item)} disabled={busy}>
                              {affordable ? '구매' : '코인 부족'}
                            </button>
                          )}
                        </>
                      )}
                      {item.owned && !item.equipped && (
                        <button type="button" className="primary" onClick={() => equip(item)} disabled={busy}>
                          입히기
                        </button>
                      )}
                      {item.equipped && (
                        <button type="button" onClick={() => unequip(item)} disabled={busy}>
                          벗기기
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </div>
  )
}
