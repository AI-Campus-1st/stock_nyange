// 글·댓글 작성자: 꾸민 냥이(착용 아이템)의 얼굴 + 닉네임 + 레벨 (API의 avatar·level)
import MascotAvatar from '../store/MascotAvatar.jsx'

export default function Author({ item }) {
  return (
    <span className="author">
      <MascotAvatar equipped={item.avatar} width={24} face title={`${item.nickname}의 냥이`} />
      {item.nickname} <span className="author-level">Lv.{item.level ?? 1}</span>
    </span>
  )
}
