'''관리자 계정 생성 (서버에서 직접 실행, 관리자 웹 화면에는 계정 생성 기능을 두지 않음)

- 컨테이너: docker compose --profile admin run --rm admin python create_admin.py
- 호스트(저장소 루트): python admin/create_admin.py
- 아이디, 표시 이름, 비밀번호를 차례로 입력 (비밀번호는 화면에 보이지 않음)
'''
import getpass
import re
import sys

from admin_core import db, security


def main():
    username = input('관리자 아이디 (영문 소문자·숫자 3~30자): ').strip()
    if not re.fullmatch(r'[a-z0-9_]{3,30}', username):
        sys.exit('아이디 형식이 맞지 않음')
    display_name = input('표시 이름 (화면·감사 기록에 표시): ').strip() or username
    password = getpass.getpass('비밀번호: ')
    problem = security.admin_password_problem(password, getpass.getpass('비밀번호 확인: '))
    if problem:
        sys.exit(problem)
    with db.connect() as conn:
        if conn.execute('SELECT 1 FROM admin_users WHERE username = %s', (username,)).fetchone():
            sys.exit('이미 있는 아이디')
        admin_id = db.create_admin(conn, username, display_name, password)
    print(f'관리자 계정 생성 완료: {username} (admin_id {admin_id})')


if __name__ == '__main__':
    main()
